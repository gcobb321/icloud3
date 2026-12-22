from ..global_variables import GlobalVariables as Gb
from ..const            import (EVLOG_NOTICE, EVLOG_ALERT, DATETIME_ZERO,
                                HIGH_INTEGER, GB_ITEM, )
from ..const_config     import (CONF_TRACK_FROM_ZONES, )
from ..const_char       import (CRLF_DOT, CRLF, RARROW2, )

from ..utils.utils      import (list_to_str, zone_dname,)
from ..utils.messaging  import (format_filename,
                                post_event, post_alert, post_internal_error,
                                post_greenbar_msg,
                                refresh_event_log, log_info_msg, log_error_msg, log_exception,
                                _evlog, _log, )
from ..utils.time_util  import (datetime_now, format_timer, time_now_secs, secs_to_time,
                                secs_to_hhmm, )
from ..utils.dist_util  import (mi_to_km, gps_distance_km, format_dist_km,)

from ..tracking.waze_route_calc_ic3 import WazeRouteCalculator

#--------------------------------------------------------------------
import traceback
import time
import sqlite3
from sqlite3 import Error
import threading
import homeassistant.util.dt as dt_util
from datetime import datetime


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   ZONES TABLE
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
ZON_ID   = 0
ZON_ZONE = 1
ZON_ENTITY_ID = 2
ZON_LAT  = 3
ZON_LONG = 4
ZON_STATUS = 5          # 0-Useable, 1=Needs Recalculate Time/Dist (resumes at midnight)
ZON_UPDATED = 6
ZON_RECALC_RECD = 7     # loc_id of the last recd recalculated for restart (0-beginning)

# Create the zones table
CREATE_ZONES_TABLE = '''
    CREATE TABLE IF NOT EXISTS zones (
        zone_id         integer PRIMARY KEY,
        zone            text NOT NULL,
        entity_id       text,
        latitude        real,
        longitude       real,
        status          integer default (0),
        updated         text default ('00/00/00 00:00:00'),
        recalc_recd     integer default (0)
    );'''

# Add zone record - [zone, latitude, longitude]
ADD_ZONE_RECORD = '''
    INSERT INTO zones(
        zone, entity_id, latitude, longitude, status, updated, recalc_recd)
    VALUES(?,?,?,?,?,?,?)
    '''

# Update zones table, zone_data - [zone, latitude, longitude, status, updated, recald_recd, id]
UPDATE_ZONES_TABLE_ZONE_NAME = '''
    UPDATE zones
        SET zone = ?
        WHERE zone_id = ?
    '''

UPDATE_ZONES_TABLE = '''
    UPDATE zones
        SET latitude = ?,
            longitude = ?,
            status = ?,
            updated = ?,
            recalc_recd = ?
        WHERE zone_id = ?
    '''

# Recalculate Time/Distance status, zone_data - [status, recalc_recd, zone_id]
#   status      - 1=Needs to be recalculated (resumes at midnight), 0=Done
#   recalc_recd - loc_id of the last location record recalculated (0=start at the beginning)
UPDATE_ZONES_RECALC_STATUS = '''
    UPDATE zones
        SET status = ?,
            recalc_recd = ?
        WHERE zone_id = ?
    '''

# Recalculate Time/Distance - Waze limits the requests (HTTP 429, ~90/hour by internet
# address, shared with tracking). It only runs while every tracked device is in a zone
# (tracking sends few Waze requests then) and spaces out the requests (~40/hour).
RECALC_SECS_BETWEEN_REQUESTS = 90

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   LOCATIONS TABLE
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
LOC_ID           = 0
LOC_ZONE_ID      = 1
LOC_LAT_LONG_KEY = 2
LOC_LAT          = 3
LOC_LONG         = 4
LOC_TIME         = 5
LOC_DIST         = 6
LOC_ADDED        = 7
LOC_LAST_USED    = 8
LOC_USAGE_CNT    = 9

# Create the locations table
CREATE_LOCATIONS_TABLE = '''
    CREATE TABLE IF NOT EXISTS locations (
        loc_id       INTEGER PRIMARY KEY,
        zone_id      INTEGER DEFAULT (0),
        lat_long_key TEXT    NOT NULL
                             DEFAULT ('0:0'),
        latitude     DECIMAL (8, 4) DEFAULT (0.0),
        longitude    DECIMAL (8, 4) DEFAULT (0.0),
        time         DECIMAL (6, 2) DEFAULT (0),
        distance     DECIMAL (8, 2) DEFAULT (0),
        added        TEXT,
        last_used    TEXT,
        usage_cnt    INTEGER DEFAULT (1)
    );'''

GET_LOCATIONS_TABLE_RECD_COUNT = '''
    SELECT count(*) FROM locations;
    '''

# Add location record - [zone_id, lat_long_key, distance, travel_time, added,
#                        last_used, usage_cnt]
ADD_LOCATION_RECORD = '''
    INSERT INTO locations(
        zone_id, lat_long_key, latitude, longitude,
        time, distance, added, last_used, usage_cnt)
    VALUES(?,?,?,?,?,?,?,?,?)
    '''

# Update locations table, location_data [last_used, usage_cnt, id]
UPDATE_LOCATION_USED = '''
    UPDATE locations
        SET last_used = ? ,
            usage_cnt = ?
        WHERE loc_id = ?
    '''

# DB Maintenance - Update locations table time & distance
UPDATE_LOCATION_TIME_DISTANCE = '''
    UPDATE locations
        SET time = ? ,
            distance = ?
        WHERE loc_id = ?
    '''

# DB Maintenance - Select duplicate zone_id and lat_long_key records
DUPLICATE_LOCATION_RECDS_SELECT = '''
    SELECT * FROM locations
        WHERE EXISTS (
            SELECT 1 FROM locations loc2
                WHERE locations.zone_id = loc2.zone_id
                    AND locations.lat_long_key = loc2.lat_long_key
                    AND locations.rowid > loc2.rowid
        );
    '''

# DB Maintenance - Delete duplicate zone_id and lat_long_key records
DUPLICATE_LOCATION_RECDS_DELETE = '''
    DELETE FROM locations
        WHERE EXISTS (
            SELECT 1 FROM locations loc2
                WHERE locations.zone_id = loc2.zone_id
                    AND locations.lat_long_key = loc2.lat_long_key
                    AND locations.rowid > loc2.rowid
        );
    '''

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
class WazeRouteHistory(object):
    def __init__(self, wazehist_used, max_distance, track_direction):

        # Flags to control db maintenance

        self.WazeRouteCalc        = None
        self.wazehist_database    = Gb.wazehist_database_filename
        self.use_wazehist_flag    = wazehist_used
        self.max_distance         = mi_to_km(max_distance)
        self.track_recd_cnt       = 0
        self.total_recd_cnt       = 0
        self.total_recds_cnt      = 0
        self.total_update_cnt     = 0
        self.total_deleted_cnt    = 0
        self.sensor_map_recds_cnt = 0
        self.sensor_map_recd_cnt  = 0
        self.track_latitude       = 0
        self.track_longitude      = 0
        self.last_lat_long_key    = ''   # Last lat:long key read
        self.last_location_recds  = []   # List of the last recds retrieved for the lat:long

        self.track_direction_north_south_flag            = track_direction in ['north-south', 'north_south']
        self.is_refreshing_map_sensor                    = False
        self.wazehist_recalculate_time_dist_abort_flag   = False
        self.wazehist_recalculate_time_dist_running_flag = False
        self.recalc_request_cnt                          = 0
        self.recalc_remaining_cnt                        = 0   # Records left in all pending zones
        self.recalc_progress_msg                         = ''  # Last progress msg (Zone, Done, ...)
        self.recalc_progress_posted_secs                 = 0   # Progress msg is posted every hour
        self.recalc_progress_args                        = ('', 0, 0)
        self.recalc_pending_progress                     = None  # (zone_dname, done, total), greenbar
        self.recalc_pending_checked_secs                 = 0     # Read from the db once a minute
        # An iCloud3 restart re-runs __init__ on this same object (start_ic3), so
        # 'Gb.WazeHist is not self' does not stop a running recalc thread. Each init gets
        # a new run id, a thread started before it stops (_is_recalc_run_replaced).
        self.recalc_run_id = getattr(self, 'recalc_run_id', 0) + 1

        self.connection = None
        self.cursor     = None
        self.lock       = None

        post_event(f"Waze History Database > {CRLF_DOT}{format_filename(self.wazehist_database)}")

        if self.use_wazehist_flag and self.connection is None:
            self.open_waze_history_database()

#--------------------------------------------------------------------
    @property
    def is_historydb_USED(self):
        return self.use_wazehist_flag

#--------------------------------------------------------------------
    def open_waze_history_database(self):
        """
        Create a database connection to the SQLite database
            specified by db_file

        Note: This sets the sql connection and cursor fields if the database
                opened successfully
        """

        try:
            self.lock       = threading.Lock()
            with self.lock:
                self.connection = sqlite3.connect(self.wazehist_database, check_same_thread=False)
                self.cursor     = self.connection.cursor()

            self._sql(CREATE_ZONES_TABLE)
            self._sql(CREATE_LOCATIONS_TABLE)

        except:
            post_internal_error(traceback.format_exc)
            self.connection = None
            self.cursor = None

        return

#--------------------------------------------------------------------
    def close_waze_history_database(self):
        '''
        Close the Waze History Database
        '''
        if self.connection is None: return

        try:
            with self.lock:
                self.connection.commit()
                self.connection.close()

        except:
            pass

        self.connection = None
        self.cursor = None

#--------------------------------------------------------------------
    def _sql(self, sql, data=None, fetchone=False, fetchall=False):
        records = None
        try:
            # 'with' releases the lock if the sql fails, otherwise all later calls hang
            with self.lock:
                if data:
                    self.cursor.execute(sql, data)
                else:
                    self.cursor.execute(sql)
                self.connection.commit()

                if fetchone:
                    records = self.cursor.fetchone()
                elif fetchall:
                    records = self.cursor.fetchall()

            return records

        except Exception as err:
            log_exception(err)
#--------------------------------------------------------------------
    def _execute(self, cursor, sql, fetchone=False, fetchall=False):
        try:
            records = None
            self.lock.acquire(True)
            cursor.execute(sql)

            if fetchone:
                records = cursor.fetchone()
            elif fetchall:
                records = cursor.fetchall()

            self.lock.release()

            return records

        except Exception as err:
            self.lock.release()
            log_exception(err)

        return None

#--------------------------------------------------------------------
    def _add_record(self, sql, data):
        '''
        General function that adds a record to a table
        :param      sql     - sql statement that will add the data
                    data    - list containing the data to be added that matches the sql stmt
        :return     rowid   - id of the added row
        '''
        try:
            self._sql(sql, data=data)
            # self.lock.acquire(True)
            # self.cursor.execute(sql, data)
            # self.connection.commit()
            # self.lock.release()

            return self.cursor.lastrowid

        except Exception as err:
            log_exception(err)
            post_internal_error(traceback.format_exc)

#--------------------------------------------------------------------
    def _update_record(self, sql, data):
        '''
        Update a record in a table
        :param      sql     - sql statement that will update the data
                    data    - list containing the data to be added that matches the sql stmt
        '''
        try:
            self._sql(sql, data=data)
            # self.lock.acquire(True)
            # self.cursor.execute(sql, data)
            # self.connection.commit()
            # self.lock.release()
            return True

        except Exception as err:
            log_exception(err)
            error_msg = f"Error updating Waze History Database, {sql}, {data}"
            log_error_msg(error_msg)
            # post_internal_error(traceback.format_exc)
            return False
#--------------------------------------------------------------------
    def _delete_record(self, table, criteria=''):
        '''
        Select a record from a table
        :param      sql     - sql statement that will select the record
                    criteria- sql select stmt WHERE clause
        '''
        sql = (f"DELETE FROM {table}")
        if criteria:
            sql += (f" WHERE {criteria}")

        self._sql(sql)

#--------------------------------------------------------------------
    def _get_record(self, table, criteria=''):
        '''
        Select a record from a table
        :param      sql     - sql statement that will select the record
                    criteria- sql select stmt WHERE clause
                                ("lat_long_key='27.3023:-80.9738'", "location_id=342")
        '''
        try:

            sql = (f"SELECT * FROM {table}")
            if criteria:
                sql += (f" WHERE {criteria}")

            record = self._sql(sql, fetchone=True)

            return record

        except:
            post_internal_error(traceback.format_exc)
            return []

#--------------------------------------------------------------------
    def _get_all_records(self, table, criteria='', orderby=''):
        '''
        Select a record from a table
        :param      sql     - sql statement that will select the record
                    criteria- sql select stmt WHERE clause
                                ("lat_long_key='27.3023:-80.9738'", "location_id=342")
        '''
        try:

            sql = (f"SELECT * FROM {table} ")
            if criteria:
                sql += (f"WHERE {criteria} ")
            if orderby:
                sql += (f"ORDER BY {orderby} ")

            records = self._sql(sql, fetchall=True)

            return records

        except:
            post_internal_error(traceback.format_exc)
            return []

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def get_location_time_dist(self, from_zone, latitude, longitude):
        '''
        Get the waze time & distance from the wacehist data base.

        Return: time        Waze route time
                distance    Waze route distance
                location_id 0 ==>   No history for this lat/long, get from Waze and add it
                            > 0 ==> The id of the recd used to update the last_used date & count
                            -1 ==>  This zone's base location is different than the base location
                                    in the zones table and the zone time/dist values need to be
                                    recalculated. Get the info from Waze and do not update the db.
        '''
        if self.connection is None: return (0, 0, 0)

        try:
            zone_id = Gb.wazehist_zone_id.get(from_zone, 0)
            if (Gb.waze_history_database_used is False
                    or zone_id == 0
                    or Gb.waze_history_max_distance == 0):
                return (0, 0, 0)

            lat_long_key = (f"{latitude:.04f}:{longitude:.04f}")
            if self.last_lat_long_key != lat_long_key:
                criteria     = (f" lat_long_key='{lat_long_key}'")
                orderby      = 'zone_id, usage_cnt DESC'
                self.last_location_recds = self._get_all_records('locations', criteria=criteria, orderby=orderby)

            if self.last_location_recds == []:
                self.last_lat_long_key = ''
                return (0, 0, 0)

            self.last_lat_long_key = lat_long_key
            for record in self.last_location_recds:
                if record[LOC_ZONE_ID] == zone_id:
                    return (record[LOC_TIME], record[LOC_DIST], record[LOC_ID])

            return (0, 0, 0)

        except:
            post_internal_error(traceback.format_exc)
            return (0, 0, 0)

#--------------------------------------------------------------------
    def add_location_record(self, zone_id, latitude, longitude, time, distance):

        if self.connection is None: return

        try:
            if zone_id < 1: return

            lat_long_key = (f"{latitude:.04f}:{longitude:.04f}")
            latitude     = round(latitude, 6)
            longitude    = round(longitude, 6)
            datetime     = datetime_now()

            location_data = [zone_id, lat_long_key, latitude, longitude,
                                time, distance, datetime, datetime, 1]

            location_id = self._add_record(ADD_LOCATION_RECORD, location_data)

            self._update_sensor_ic3_wazehist_track(latitude, longitude)

            return location_id

        except:
            post_internal_error(traceback.format_exc)
            return -1

#--------------------------------------------------------------------
    def update_usage_cnt(self, location_id):
        '''
        Update the location record's last_used date & update the usage counter
        '''

        if self.connection is None: return

        try:
            if location_id < 1:
                return

            sql = (f"SELECT * FROM locations WHERE loc_id={location_id}")


            record = self._sql(sql, fetchone=True)
            # self.lock.acquire(True)
            # self.cursor.execute(sql)
            # record = self.cursor.fetchone()
            # self.lock.release()

            cnt = record[LOC_USAGE_CNT] + 1
            usage_data = [datetime_now(), cnt, location_id]

            self._update_record(UPDATE_LOCATION_USED, usage_data)

        except:
            post_internal_error(traceback.format_exc)

#--------------------------------------------------------------------
    def compress_wazehist_database(self):
        """ Compress the WazeHist Database """

        if self.connection is None: return

        # cursor = self.connection.cursor()
        vac_conn = sqlite3.connect(self.wazehist_database,
                                    check_same_thread=False,
                                    isolation_level=None)
        vac_cursor = vac_conn.cursor()
        try:
            # records = self._execute(cursor, DUPLICATE_LOCATION_RECDS_SELECT, fetchall=True)
            records = self._execute(vac_cursor, DUPLICATE_LOCATION_RECDS_SELECT, fetchall=True)

            if records != []:
                post_event(f"Waze History Database > Deleted Duplicate Recds, Count-{len(records)}")

                self._execute(vac_cursor, DUPLICATE_LOCATION_RECDS_DELETE)

            self._execute(vac_cursor, "VACUUM;")
            vac_conn.commit()

        except Exception as err:
            log_exception(err)

        recd_cnts = self._execute(vac_cursor, GET_LOCATIONS_TABLE_RECD_COUNT, fetchone=True)
        post_event(f"Waze History Database > Compressed, Record Count-{recd_cnts[0]}")

        vac_cursor.close()
        vac_conn.close()


#--------------------------------------------------------------------
    def __repr__(self):
        return (f"<WazeHistory>")

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   Waze History Database MAINTENANCE SETUP
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def end_of_day_maintenance(self):
        try:
            waze_process = ''

            waze_process = 'Delete Invalid Records'
            self.wazehist_delete_invalid_records()

            waze_process = 'Compress Waze History Database'
            self.compress_wazehist_database()

            waze_process = 'Update Waze Map Sensor'
            self.wazehist_update_track_sensor()

            # Start a scheduled recalculation or resume the one that was not finished
            waze_process = 'Recalculate Travel Time/Distance'
            if Gb.is_recalc_wazehist_time_dist:
                Gb.is_recalc_wazehist_time_dist = False
                self.wazehist_recalculate_time_dist_all_zones(start_new=True)
            elif self.is_recalc_pending:
                self.wazehist_recalculate_time_dist_all_zones()

        except Exception as err:
            post_event("Waze History > An error occurred during end-of-day maintenance, "
                        f"Step-{waze_process}, "
                        f"Error-{err}")
            log_exception(err)
            pass

#--------------------------------------------------------------------
    def load_track_from_zone_table(self):
        '''
        Cycle through the tracked from zones and see if the zone and it's location is in the
        zones table. Save the zone_id that will be used to access the data in locations table.
        - If not, add it.
        - If it is there, check the location to see if it is different than the one used to
            get the waze route distances & times.
        - If it has been changed, the zone's locations need to be updated with new distances
            & times or deleted.
        '''

        if self.connection is None: return

        try:
            # Check to see if all tracked from zones are in the zones table
            Gb.wazehist_zone_id = {}

            for from_zone, Zone in Gb.TrackedZones_by_zone.items():
                criteria = f"entity_id='{Zone.zone_entity_id}'"
                zone_recd = self._get_record('zones', criteria)

                if zone_recd is None:
                    # Add new Tracked From Zone record
                    zone_data = [from_zone, Zone.zone_entity_id, Zone.latitude, Zone.longitude, 0, datetime_now(), 0]
                    zone_id   = self._add_record(ADD_ZONE_RECORD, zone_data)
                    Gb.wazehist_zone_id[from_zone] = zone_id

                    continue

                # Fix the zone name if it different than the HA entity registry file. It was probably changed
                # by the user and needs to be corrected since the zone name is used to determine the tracked
                # from zone
                if from_zone != zone_recd[ZON_ZONE]:
                    zone_data = [from_zone, zone_recd[ZON_ID]]

                    self._update_record(UPDATE_ZONES_TABLE_ZONE_NAME, zone_data)

                Gb.wazehist_zone_id[from_zone] = zone_recd[ZON_ID]

                criteria  = f"zone_id='{zone_recd[ZON_ID]}'"
                loc_recds = self._get_all_records('locations', criteria=criteria)

                # If the zone location was changed by more than 100m, all waze distances/times
                # need to be updated to the new location during the midnight maintenance check
                zone_recd_gps = (zone_recd[ZON_LAT], zone_recd[ZON_LONG])
                zone_distance_check = gps_distance_km(Zone.gps, zone_recd_gps)
                if zone_distance_check > .100:
                    Gb.wazehist_zone_id[from_zone] = zone_recd[ZON_ID] * -1
                    evlog_alert_msg = f"Waze History > {Zone.dname} Zone has moved and will not be used"
                    event_msg =(f"{EVLOG_ALERT}Waze History > {Zone.dname} Zone > Location has changed. "
                                f"It is {format_dist_km(zone_distance_check)} from HistDB location (>100m). "
                                f"The Waze History will not be used for this zone. "
                                f"Used by Location Recds-{len(loc_recds)}. "
                                f"{CRLF}{CRLF}Do one of the following:"
                                f"{CRLF}1. Reset time/dist data now > `Event Log > Action > WazeHistory-"
                                f"Recalculate Route Time/Dist`"
                                f"{CRLF}or"
                                f"{CRLF}2. Reset time/dist data at midnight > Already Scheduled")

                    if zone_distance_check > 5:
                        event_msg+=(f"{CRLF}{'-'*80}"
                                    f"{CRLF}{Zone.dname} Zone > THIS ZONE HAS MOVED MORE THAN 5km "
                                    f"AND WILL BE REMOVED FROM THE WAZE HISTORY DATABASE")
                        evlog_alert_msg = (f"Waze History > {Zone.dname} Zone has moved "
                                            f"{format_dist_km(zone_distance_check)} and will be removed "
                                            f"from the Waze History Database")
                    post_event(event_msg)
                    post_greenbar_msg(evlog_alert_msg)

                self._update_sensor_ic3_wazehist_track(Zone.latitude5, Zone.longitude5)

        except:
            post_internal_error(traceback.format_exc)

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   Waze History Database MAINTENANCE - UPDATE TIME/DISTANCE VALUES, COMPRESS DATABASE
#   NOTE: RUNS EACH NIGHT AT MIDNIGHT
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def wazehist_recalculate_time_dist_all_zones(self, start_new=False):
        '''
        Start the Recalculate Time/Distance in a background thread so it does not hold up
        tracking.

        start_new:
            True  - Mark every zone as needing a recalculation and start at the beginning
            False - Resume the zones that were not finished (zones.status=1)

        Waze limits the requests (HTTP 429, ~90/hour by internet address). It only runs
        while every tracked device is in a zone and the requests are spread out
        (RECALC_SECS_BETWEEN_REQUESTS). When it stops, it is resumed by the 5-min timer
        in icloud3_main when every tracked device is in a zone again.
        '''
        if self.connection is None: return
        if self.wazehist_recalculate_time_dist_running_flag: return

        try:
            # Set another WazeRouteCalc object so recalculating all of the history will not effect
            # calling Waze when updating a tracked device's info
            if self.WazeRouteCalc is None:
                self.WazeRouteCalc = WazeRouteCalculator(Gb.Waze.waze_region, Gb.Waze.waze_realtime)

            if start_new:
                for zone, zone_id in Gb.wazehist_zone_id.items():
                    if zone_id != HIGH_INTEGER:
                        self._update_record(UPDATE_ZONES_RECALC_STATUS, [1, 0, abs(zone_id)])

            if self.is_recalc_pending is False:
                return

            # Wait for every tracked device to be in a zone and for a Waze pause to end.
            # Only post a msg for a new run, a resume is checked every 5-mins.
            if Gb.Waze.error_server_unavailable_secs > time_now_secs():
                if start_new:
                    post_event( f"{EVLOG_NOTICE}WazeHist Recalc > "
                                f"Waze is paused until "
                                f"{secs_to_time(Gb.Waze.error_server_unavailable_secs)}, "
                                f"Starts when all devices are in a zone after that")
                return

            if self.is_every_device_in_a_zone is False:
                if start_new:
                    post_event( f"{EVLOG_NOTICE}WazeHist Recalc > "
                                f"Starts when all devices are in a zone")
                return

            self.wazehist_recalculate_time_dist_abort_flag   = False
            self.wazehist_recalculate_time_dist_running_flag = True
            recalc_thread = threading.Thread(target=self.wazehist_recalculate_time_dist,
                                name='iCloud3-WazeHistRecalc',
                                daemon=True)
            recalc_thread.recalc_run_id = self.recalc_run_id
            recalc_thread.start()

        except Exception as err:
            log_exception(err)
            self.wazehist_recalculate_time_dist_running_flag = False
            post_event("Waze Hist > Error encountered recalculating time/distance values")

#--------------------------------------------------------------------
    @property
    def is_recalc_pending(self):
        '''
        A zone still needs to be recalculated (zones.status=1). This is saved in the
        database so the recalculation resumes after a restart.
        '''
        if self.connection is None: return False

        try:
            zone_ids = [str(abs(zone_id)) for zone_id in Gb.wazehist_zone_id.values()
                                            if zone_id != HIGH_INTEGER]
            if zone_ids == []:
                return False

            criteria = f"status=1 AND zone_id IN ({','.join(zone_ids)})"
            return self._get_record('zones', criteria) is not None

        except Exception as err:
            log_exception(err)
            return False

#--------------------------------------------------------------------
    def wazehist_recalculate_cancel(self):
        '''
        Cancelled by the user. Clear the zones still waiting so it does not resume.
        '''
        for zone_id in Gb.wazehist_zone_id.values():
            if zone_id != HIGH_INTEGER:
                self._update_record(UPDATE_ZONES_RECALC_STATUS, [0, 0, abs(zone_id)])
        self.recalc_pending_checked_secs = 0     # Refresh the greenbar counts

#--------------------------------------------------------------------
    @property
    def is_every_device_in_a_zone(self):
        '''
        Every tracked device (not paused) is in a zone, not a Stationary Zone. Tracking
        sends few Waze requests then, so the Recalculate can use them. A device in a
        Stationary Zone still uses Waze for the distance to the tracked from zone.
        '''
        try:
            for Device in Gb.Devices_by_devicename_tracked.values():
                if Device.is_tracking_paused:
                    continue
                if Device.isin_nonstatzone is False:
                    return False
            return True

        except Exception as err:
            log_exception(err)
            return False

#--------------------------------------------------------------------
    def _is_recalc_stopped(self):
        '''
        Stop the recalculation if it was cancelled, iCloud3 was restarted (a new
        WazeRouteHistory object), the Waze requests are paused (429, server error)
        or a tracked device left its zone
        '''
        return (self.wazehist_recalculate_time_dist_abort_flag
                or self.connection is None
                or Gb.WazeHist is not self
                or self._is_recalc_run_replaced
                or Gb.internet_error
                or Gb.Waze.error_server_unavailable_secs > time_now_secs()
                or self.is_every_device_in_a_zone is False)

#--------------------------------------------------------------------
    @property
    def _is_recalc_run_replaced(self):
        '''
        True in a recalc thread started before iCloud3 was restarted (__init__ re-run).
        Always False outside the recalc thread.
        '''
        return (getattr(threading.current_thread(), 'recalc_run_id', self.recalc_run_id)
                    != self.recalc_run_id)

#--------------------------------------------------------------------
    def _recalc_wait(self):
        '''
        Wait between the Waze requests. Check for a stop every few secs so a cancel
        is handled right away.
        '''
        wait_until_secs = time_now_secs() + RECALC_SECS_BETWEEN_REQUESTS
        while time_now_secs() < wait_until_secs:
            if self._is_recalc_stopped():
                return
            time.sleep(5)

#--------------------------------------------------------------------
    def _recalc_zone_criteria(self, zone_id, zone_recd):
        '''
        The locations criteria for the zone's records not recalculated yet. They start
        after the lat_long_key of the last record done (zones.recalc_recd=loc_id). If that
        record no longer exists, start at the beginning.

        Return: criteria, last_loc_id (0=start at the beginning)
        '''
        criteria = f"zone_id={zone_id}"
        last_loc_id = zone_recd[ZON_RECALC_RECD] or 0
        if last_loc_id > 0:
            last_recd = self._get_record('locations', f"loc_id={last_loc_id}")
            if last_recd is not None and last_recd[LOC_ZONE_ID] == zone_id:
                criteria += f" AND lat_long_key > '{last_recd[LOC_LAT_LONG_KEY]}'"
            else:
                last_loc_id = 0

        return criteria, last_loc_id

#--------------------------------------------------------------------
    def _recalc_remaining_recd_cnt(self):
        '''
        Number of records not recalculated yet in all of the pending zones
        '''
        remaining_cnt = 0
        for zone, zone_id in Gb.wazehist_zone_id.items():
            if zone_id == HIGH_INTEGER:
                continue
            zone_id   = abs(zone_id)
            zone_recd = self._get_record('zones', f"zone_id={zone_id}")
            if zone_recd is None or zone_recd[ZON_STATUS] != 1:
                continue

            criteria, last_loc_id = self._recalc_zone_criteria(zone_id, zone_recd)
            cnt_recd = self._sql(f"SELECT count(*) FROM locations WHERE {criteria}", fetchone=True)
            remaining_cnt += cnt_recd[0] if cnt_recd else 0

        return remaining_cnt

#--------------------------------------------------------------------
    def _recalc_remaining_time_msg(self, done_time=False):
        '''
        Estimated time left (one Waze request every RECALC_SECS_BETWEEN_REQUESTS). It only
        runs while every tracked device is in a zone so it takes longer when someone leaves.

        Return: '1.4 days' or '1.4 days (Sun 3:04a)' ('3.5 hrs (9:45p)' if done today)
        '''
        remaining_secs = self.recalc_remaining_cnt * RECALC_SECS_BETWEEN_REQUESTS
        time_msg = format_timer(remaining_secs)
        if done_time is False:
            return time_msg

        done_secs = time_now_secs() + remaining_secs
        done_at   = secs_to_hhmm(done_secs)
        if datetime.fromtimestamp(done_secs).date() != datetime.now().date():
            done_at = f"{datetime.fromtimestamp(done_secs).strftime('%a')} {done_at}"

        return f"{time_msg} ({done_at})"

#--------------------------------------------------------------------
    def _recalc_progress(self, zone_dname, done_cnt, zone_recd_cnt, est_time=True):
        '''
        The progress text used by every Recalculate msg (EvLog and greenbar) so they all
        have the same format. The counts are for the zone being recalculated and include
        the records done before a resume. The time covers every zone not done yet.
        est_time=False is used when it stopped (there is no completion time then).

        Return: 'Zone-Home, Recd-276 of 1229 (22%), Estimate Time Left-1.1 days (Sun 3:08a)'
        '''
        self.recalc_progress_msg  = self._recalc_progress_counts(zone_dname, done_cnt, zone_recd_cnt)
        self.recalc_progress_args = (zone_dname, done_cnt, zone_recd_cnt)
        if self.recalc_remaining_cnt > 0 and est_time:
            self.recalc_progress_msg += (f", Estimate Time Left-"
                                        f"{self._recalc_remaining_time_msg(done_time=True)}")

        return self.recalc_progress_msg

#--------------------------------------------------------------------
    @staticmethod
    def _recalc_progress_counts(zone_dname, done_cnt, zone_recd_cnt):
        '''
        Return: 'Zone-Home, Recd-276 of 1229 (22%)'
        '''
        done_pct = (done_cnt / zone_recd_cnt * 100) if zone_recd_cnt else 100
        return (f"Zone-{zone_dname}, "
                f"Recd-{done_cnt} of {zone_recd_cnt} ({done_pct:.0f}%)")

#--------------------------------------------------------------------
    def recalc_greenbar_msg(self):
        '''
        The Recalculate greenbar line. icloud3_main adds it to the greenbar alerts it
        rebuilds every 5-secs, it is the only place the greenbar is updated. (A running
        Recalculate used to post its own msg and stop the rebuild, other msgs like
        'Auth with TrustToken' were then never cleared.)

        Return: '' or
            Running - 'WazeHist Recalc > Zone-Home, Recd-290 of 1229 (24%),
                        Estimate Time Left-22.9 hrs (Sun 3:16a)
                        Select Action > WazeHist Recalculate... again to cancel'
            Waiting - 'WazeHist Recalc > Zone-Home, Recd-290 of 1229 (24%),
                        Resumes at 7:25a' (after a restart, a device is away, Waze paused)
        '''
        if self.connection is None:
            return ''

        if self.wazehist_recalculate_time_dist_running_flag:
            if self.recalc_progress_msg == '':
                return ''
            return (f"{GB_ITEM}WazeHist Recalc > {self.recalc_progress_msg}"
                    f"{CRLF}Select Action > WazeHist Recalculate... again to cancel")

        try:
            # This is called every 5-secs, read the counts from the database once a minute
            if time_now_secs() >= self.recalc_pending_checked_secs + 60:
                self.recalc_pending_checked_secs = time_now_secs()
                self.recalc_pending_progress = self._recalc_pending_progress()

            if self.recalc_pending_progress is None:
                return ''

            # Resumed by the icloud3_main 5-min timer when every tracked device is in a zone
            if Gb.Waze.error_server_unavailable_secs > time_now_secs():
                resume_msg = (f"Resumes after "
                                f"{secs_to_hhmm(Gb.Waze.error_server_unavailable_secs)} "
                                f"when all devices are in a zone")
            elif self.is_every_device_in_a_zone is False:
                resume_msg = "Resumes when all devices are in a zone"
            else:
                secs_now   = time_now_secs()
                resume_msg = f"Resumes at {secs_to_hhmm(secs_now - (secs_now % 300) + 300)}"

            return (f"{GB_ITEM}WazeHist Recalc > "
                    f"{self._recalc_progress_counts(*self.recalc_pending_progress)}, "
                    f"{resume_msg}")

        except Exception as err:
            log_exception(err)
            return ''

#--------------------------------------------------------------------
    def _recalc_pending_progress(self):
        '''
        The counts for the first zone that is waiting to be recalculated

        Return: (zone_dname, done_cnt, zone_recd_cnt) or None if nothing is waiting
        '''
        for zone, zone_id in Gb.wazehist_zone_id.items():
            if zone_id == HIGH_INTEGER:
                continue
            zone_id   = abs(zone_id)
            zone_recd = self._get_record('zones', f"zone_id={zone_id}")
            if zone_recd is None or zone_recd[ZON_STATUS] != 1:
                continue

            criteria, last_loc_id = self._recalc_zone_criteria(zone_id, zone_recd)
            remaining_recd = self._sql(f"SELECT count(*) FROM locations WHERE {criteria}", fetchone=True)
            zone_recd_cnt  = self._sql(f"SELECT count(*) FROM locations WHERE zone_id={zone_id}", fetchone=True)
            remaining_cnt  = remaining_recd[0] if remaining_recd else 0
            zone_recd_cnt  = zone_recd_cnt[0]  if zone_recd_cnt  else 0
            Zone = Gb.Zones_by_zone.get(zone)

            return (Zone.dname if Zone else zone, zone_recd_cnt - remaining_cnt, zone_recd_cnt)

        return None

#--------------------------------------------------------------------
    def wazehist_recalculate_time_dist(self):
        '''
        Runs in a background thread started by wazehist_recalculate_time_dist_all_zones.
        Recalculate the time/distance values from the zone's current location for each
        zone that needs it (zones.status=1). The last record done is saved in the zone's
        recalc_recd field so the next run starts after it.
        '''
        start_time = time.perf_counter()
        self.total_recd_cnt = self.total_recds_cnt = self.total_update_cnt = self.total_deleted_cnt = 0
        self.recalc_request_cnt = 0
        stopped_msg = ''
        is_finished = False

        try:
            self.recalc_remaining_cnt = self._recalc_remaining_recd_cnt()

            if Gb.Waze.error_server_unavailable_secs > time_now_secs():
                stopped_msg = (f"Waze is paused until "
                                f"{secs_to_time(Gb.Waze.error_server_unavailable_secs)}")

            else:
                self.recalc_progress_msg = ''
                for zone, zone_id in list(Gb.wazehist_zone_id.items()):
                    if zone_id == HIGH_INTEGER:
                        continue

                    zone_recd = self._get_record('zones', f"zone_id={abs(zone_id)}")
                    if zone_recd is None or zone_recd[ZON_STATUS] != 1:
                        continue

                    zone_finished = self._recalc_zone(zone, zone_id, zone_recd)

                    if zone_finished is False:
                        break

                is_finished = (self._is_recalc_stopped() is False
                                    and self.is_recalc_pending is False)

            if self.wazehist_recalculate_time_dist_abort_flag:
                self.wazehist_recalculate_cancel()
                stopped_msg = 'Cancelled'

            elif stopped_msg == '' and is_finished is False:
                if Gb.Waze.error_server_unavailable_secs > time_now_secs():
                    stopped_msg = (f"Waze is paused until "
                                    f"{secs_to_time(Gb.Waze.error_server_unavailable_secs)}")
                elif Gb.internet_error:
                    stopped_msg = 'Internet error'
                elif self.is_every_device_in_a_zone is False:
                    stopped_msg = 'A tracked device is not in a zone'

        except:
            post_internal_error(traceback.format_exc)

        # iCloud3 was restarted. The flags belong to the new run (it resumes from the
        # db), do not reset them or post the Stopped msg.
        if self._is_recalc_run_replaced:
            log_info_msg("WazeHist Recalc > Stopped, iCloud3 Restarted")
            return

        if Gb.WazeHist is self and self.connection is not None:
            self.compress_wazehist_database()

            running_time = time.perf_counter() - start_time
            if is_finished:
                post_event( f"{EVLOG_NOTICE}WazeHist Recalc > Completed, "
                            f"Updated-{self.total_update_cnt}, "
                            f"Waze Requests-{self.recalc_request_cnt}, "
                            f"Time-{format_timer(running_time)}")
            else:
                event_msg =(f"{EVLOG_NOTICE}WazeHist Recalc > Stopped, "
                            f"{stopped_msg}, ")
                if self.recalc_progress_msg:
                    event_msg += f"{self._recalc_progress(*self.recalc_progress_args, est_time=False)}, "
                event_msg +=(f"Updated-{self.total_update_cnt}, "
                            f"Waze Requests-{self.recalc_request_cnt}, "
                            f"Time-{format_timer(running_time)}")
                if self.wazehist_recalculate_time_dist_abort_flag is False:
                    event_msg += ", Resumes when all devices are in a zone"
                post_event(event_msg)
            refresh_event_log()

        self.wazehist_recalculate_time_dist_running_flag = False
        self.wazehist_recalculate_time_dist_abort_flag   = False
        self.recalc_pending_checked_secs                 = 0     # Refresh the greenbar counts

#--------------------------------------------------------------------
    def _recalc_zone(self, zone, zone_id, zone_recd):
        '''
        Recalculate the zone's records, starting after the last one done.

        Return:
            True  - All of the zone's records are done
            False - Stopped (cancelled, Waze paused, request limit reached)
        '''
        Zone          = Gb.Zones_by_zone[zone]
        zone_dname    = Zone.dname
        zone_from_loc = f"{Zone.latitude},{Zone.longitude}"
        zone_id       = abs(zone_id)

        criteria, last_loc_id = self._recalc_zone_criteria(zone_id, zone_recd)

        records = self._get_all_records('locations', criteria=criteria,
                                                    orderby="lat_long_key, loc_id")
        records = records or []
        zone_recd_cnt = len(self._get_all_records('locations', criteria=f"zone_id={zone_id}") or [])
        done_before_cnt = zone_recd_cnt - len(records)     # Done before a resume

        event_msg =(f"{EVLOG_NOTICE}WazeHist Recalc > "
                    f"{'Resumed' if last_loc_id else 'Started'}, "
                    f"{self._recalc_progress(zone_dname, done_before_cnt, zone_recd_cnt)}, "
                    f"Request Interval-{RECALC_SECS_BETWEEN_REQUESTS}s")
        post_event(event_msg)
        self.recalc_progress_posted_secs = time_now_secs()
        refresh_event_log()

        recd_cnt    = 0
        update_cnt  = 0
        deleted_cnt = 0
        last_recd_lat_long_key = ''
        last_recd_loc_id       = 0
        zone_finished          = True

        for record in records:
            if self._is_recalc_stopped():
                zone_finished = False
                break

            try:
                # If this record's location key is the same as the last one,
                # increase the usage count of the last recd and delete this recd
                if record[LOC_LAT_LONG_KEY] == last_recd_lat_long_key:
                    self.update_usage_cnt(last_recd_loc_id)
                    self._delete_record('locations', f"loc_id={record[LOC_ID]}")
                    log_info_msg(   f"Waze History > updated, (#{recd_cnt}), "
                                    f"deleted duplicate record, "
                                    f"LocationKey-{record[LOC_LAT_LONG_KEY]}, "
                                    f"id-{record[LOC_ID]}")
                    deleted_cnt += 1
                    update_cnt  += 1
                    recd_cnt    += 1
                    self.recalc_remaining_cnt = max(self.recalc_remaining_cnt - 1, 0)
                    continue

                # Space out the Waze requests so tracking can still use Waze
                if self.recalc_request_cnt > 0:
                    self._recalc_wait()
                    if self._is_recalc_stopped():
                        zone_finished = False
                        break

                self.recalc_request_cnt += 1
                update_time_flag, update_dist_flag, new_time, new_dist = \
                            self._update_wazehist_record(
                                                    recd_cnt,
                                                    zone_from_loc,
                                                    record[LOC_LAT_LONG_KEY],
                                                    record[LOC_ID],
                                                    record[LOC_TIME],
                                                    record[LOC_DIST])

                # iCloud3 was restarted during the request (WazeRouteCalc was reset)
                if self._is_recalc_run_replaced:
                    zone_finished = False
                    break

                # Waze is limiting requests (HTTP 429). Stop and pause Waze for tracking
                # too. This record was not done and is the first one next time.
                if self.WazeRouteCalc.is_rate_limited:
                    Gb.Waze._pause_waze_rate_limited(self.WazeRouteCalc.retry_after_secs)
                    zone_finished = False
                    break

                recd_cnt += 1
                self.recalc_remaining_cnt = max(self.recalc_remaining_cnt - 1, 0)
                last_recd_lat_long_key = record[LOC_LAT_LONG_KEY]
                last_recd_loc_id       = record[LOC_ID]

                if update_time_flag or update_dist_flag:
                    update_cnt += 1

                # Save the last record done so the next run starts after it
                self._update_record(UPDATE_ZONES_RECALC_STATUS, [1, last_recd_loc_id, zone_id])

                progress_msg = self._recalc_progress(zone_dname,
                                                    done_before_cnt + recd_cnt, zone_recd_cnt)

                # Post the progress every hour
                if time_now_secs() >= self.recalc_progress_posted_secs + 3600:
                    post_event(f"WazeHist Recalc > {progress_msg}")
                    self.recalc_progress_posted_secs = time_now_secs()

            except:
                post_internal_error(traceback.format_exc)

        try:
            #** 5/15/2022 Delete all records with invalid times or distances
            self._delete_record('locations', 'time < 0 or distance < 0')
        except:
            post_internal_error(traceback.format_exc)

        if zone_finished:
            # Save the zone's new location, it is used again (zone_id > 0)
            zone_data = [Zone.latitude5, Zone.longitude5, 0, datetime_now(), 0, zone_id]
            self._update_record(UPDATE_ZONES_TABLE, zone_data)
            if Gb.wazehist_zone_id.get(zone, 0) == -zone_id:
                Gb.wazehist_zone_id[zone] = zone_id
            self.last_lat_long_key = ''         # Do not reuse the records read before the update

        self.total_recd_cnt    += recd_cnt
        self.total_recds_cnt   += len(records)
        self.total_update_cnt  += update_cnt
        self.total_deleted_cnt += deleted_cnt

        # A stopped zone is in the Stopped msg (wazehist_recalculate_time_dist)
        if zone_finished:
            post_event( f"WazeHist Recalc > Finished, "
                        f"{self._recalc_progress(zone_dname, zone_recd_cnt, zone_recd_cnt)}, "
                        f"Updated-{update_cnt}")

        return zone_finished

#--------------------------------------------------------------------
    def _update_wazehist_record(self, recd_cnt, zone_from_loc, wazehist_to_loc,
                                            loc_id, current_time, current_dist):
        '''
        Get the waze time & distance and update the wazehist db if:
            - time difference > +- 15-sec
            - distance difference > 50m
        '''
        if self.wazehist_recalculate_time_dist_abort_flag:
            return False, False, 0, 0

        wazehist_to_loc  = wazehist_to_loc.replace(':', ',')

        # A local reference, an iCloud3 restart sets self.WazeRouteCalc to None
        WazeRouteCalc = self.WazeRouteCalc
        if WazeRouteCalc is None:
            return False, False, 0, 0

        new_time  = current_time
        new_dist  = current_dist
        retry_cnt = 0
        while retry_cnt < 3:
            try:
                from_lat, from_long = zone_from_loc.split(',')
                to_lat  , to_long   = wazehist_to_loc.split(',')

                new_time, new_dist = \
                            WazeRouteCalc.calc_route_info  (from_lat, from_long,
                                                                    to_lat, to_long,
                                                                    log_results_flag=False)
                break

            # calc_route_info handles its own errors, this is a bad zone/wazehist location.
            # Count it so the loop ends
            except Exception as err:
                retry_cnt += 1
                log_exception(err)
                # post_internal_error('Update WazeHist Recd', traceback.format_exc)

        #** 5/15/2022 Make sure values are above 0
        if (new_time < 0 or new_dist < 0):
            return False, False, 0, 0

        update_time_flag = (abs(new_time - current_time) > .25)
        update_dist_flag = (abs(new_dist - current_dist) > .05)

        if (update_time_flag is False
                and update_dist_flag is False):
            return update_time_flag, update_dist_flag, new_time, new_dist

        new_time = round(new_time, 2)
        new_dist = round(new_dist, 3)

        route_data = [new_time, new_dist, loc_id]

        self._update_record(UPDATE_LOCATION_TIME_DISTANCE, route_data)

        # log_msg = (f"Waze History > updated (#{recd_cnt}), "
        #             f"Time({current_time:0.1f}{RARROW}{new_time:0.1f}min), "
        #             f"Dist({current_dist:0.1f}{RARROW}{new_dist:0.1f}km), "
        #             f"id={loc_id}")
        # log_info_msg(log_msg)

        return update_time_flag, update_dist_flag, new_time, new_dist

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   WAZE HISTORY TRACK SENSOR UPDATE, RUNS EACH NIGHT AT MIDNIGHT
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def wazehist_delete_invalid_records(self, zone_ids=None):

        if self.connection is None: return

        # Cycle through moved zones, delete any > 5km from db zone location
        moved_zones = {zone_name:abs(zone_id) for (zone_name, zone_id) in Gb.wazehist_zone_id.items() if zone_id < 0}

        for zone_name, zone_id in moved_zones.items():
            try:
                criteria = f"zone_id='{zone_id}'"
                zone_recd = self._get_record('zones', criteria)
                Zone = Gb.Zones_by_zone[zone_name]
                zone_recd_gps = (zone_recd[ZON_LAT], zone_recd[ZON_LONG])
                zone_distance_check = gps_distance_km(Zone.gps, zone_recd_gps)
                if zone_distance_check > 5:
                    Gb.wazehist_zone_id[zone_name] = HIGH_INTEGER

                # Recalculate the zone's time/distance values from its new location. It
                # stays unused (zone_id < 0) until the recalculation finishes.
                elif zone_recd[ZON_STATUS] != 1:
                    self._update_record(UPDATE_ZONES_RECALC_STATUS, [1, 0, zone_id])

            except Exception as err:
                log_exception(err)
                post_event(f"Waze History > Error removing {zone_name} from History Database")

        # Delete invalid zones
        deleted_msg = ""
        zone_ids = str([abs(v) for v in Gb.wazehist_zone_id.values()]).replace('[', '').replace(']', '')
        criteria = f" zone_id NOT IN ({zone_ids})"

        records = self._get_all_records('zones', criteria=criteria)
        if records:
            zones = set()
            zones = {zone[1] for zone in records}
            deleted_msg += f"{CRLF_DOT}Zones - {list_to_str(zones)}"
            self._delete_record('zones', criteria=criteria)

        records = self._get_all_records('locations', criteria=criteria)
        if records:
            deleted_msg += f"{CRLF_DOT}Locations - {len(records)} records"
            self._delete_record('locations', criteria=criteria)

        if deleted_msg != "":
            post_event( f"Waze History > Delete records for zones not "
                        f"tracked from: {deleted_msg}:")

    #------------------------------------------------------------------------------
    def wazehist_update_track_sensor(self):
        '''
        Cycle through all recds in the locations table and fill in the latitude/longitude
        of the sensor.icloud3_wazehist_track entity. This lets you see all the locations
        in the wazehist database on a lovelace map.
        '''

        if self.connection is None: return
        if self.is_refreshing_map_sensor:
            post_event( f"HA Map Locations Refresh in process, "
                        f"RecdsLeft-{self.sensor_map_recds_cnt-self.sensor_map_recd_cnt}")
            return

        self.sensor_map_recds_cnt = self.sensor_map_recd_cnt = 0
        self.is_refreshing_map_sensor = True

        if self.track_direction_north_south_flag:
            orderby = 'latitude, longitude'
            orderby_text = "North-South"
        else:
            orderby = 'longitude, latitude'
            orderby_text = "East-West"

        records = self._get_all_records('locations', orderby=orderby)
        self.sensor_map_recds_cnt = len(records)

        if self.connection is None:
            post_event( f"{EVLOG_NOTICE}Waze History Database is disabled in the "
                        "iCloud3 configuration")

        post_event( f"Waze History > Refreshing HA Map locations for"
                    f"{CRLF_DOT}Sensor-sensor.icloud3_wazehist_track"
                    f"{CRLF_DOT}RecordCnt-{self.sensor_map_recds_cnt}, "
                    f"OrderedBy-{orderby_text}")

        try:
            self.sensor_map_recd_cnt = 0
            self._update_sensor_ic3_wazehist_track(Gb.HomeZone.latitude, Gb.HomeZone.longitude)

            for record in records:
                self.sensor_map_recd_cnt += 1
                # if (self.sensor_map_recd_cnt % 500) == 0:
                    # post_event( f"Waze History > Update wazehist_track sensor, "
                    #             f"{self.sensor_map_recd_cnt} of {self.sensor_map_recds_cnt}")

                self._update_sensor_ic3_wazehist_track(record[LOC_LAT], record[LOC_LONG])

            self._update_sensor_ic3_wazehist_track(Gb.HomeZone.latitude, Gb.HomeZone.longitude)
            # post_event( f"Waze History > Update wazehist_track sensor, "
            #             f"{self.sensor_map_recd_cnt} of {self.sensor_map_recds_cnt}")
            post_event(f"Waze History > Update HA Map locations, Complete")

        except Exception as err:
            log_exception(err)

        self.is_refreshing_map_sensor = False

#--------------------------------------------------------------------
    def _update_sensor_ic3_wazehist_track(self, latitude, longitude):
        '''
        Update the sensor with the latitude/longitude locations
        '''
        try:
            if Gb.WazeHist and Gb.WazeHistTrackSensor:
                self.track_recd_cnt += 1
                self.track_latitude  = latitude
                self.track_longitude = longitude
                Gb.WazeHistTrackSensor.async_update_sensor()

        except Exception as err:
            log_exception(err)

