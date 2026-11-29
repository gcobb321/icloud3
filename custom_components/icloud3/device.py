#------------------------------------------------------------------------------
#
#   This module handles all device data
#
#------------------------------------------------------------------------------
from .global_variables  import GlobalVariables as Gb
from .const             import (DEVICE_TRACKER, DEVICE_TRACKER_DOT,
                                NOTIFY, DISTANCE_TO_DEVICES, NEAR_DEVICE_DISTANCE,
                                DISTANCE_TO_OTHER_DEVICES, DISTANCE_TO_OTHER_DEVICES_DATETIME,
                                HOME, HOME_FNAME, NOT_HOME, NOT_SET, UNKNOWN, NOT_HOME_ZONES,
                                EVLOG_ALERT, EVLOG_UPDATE_BARS,
                                TOWARDS, AWAY, AWAY_FROM, INZONE, STATIONARY, STATIONARY_FNAME,
                                TOWARDS_HOME, AWAY_FROM_HOME, INZONE_HOME, INZONE_STATZONE,
                                STATE_TO_ZONE_BASE, DEVICE_TRACKER_STATE,
                                PAUSED, PAUSED_CAPS, RESUMING,
                                DATETIME_ZERO, HHMMSS_ZERO,HHMM_ZERO, HIGH_INTEGER,
                                TRACKING_NORMAL, TRACKING_PAUSED, TRACKING_RESUMED,
                                LAST_CHANGED_SECS, LAST_CHANGED_TIME, LAST_UPDATED_SECS, LAST_UPDATED_TIME,
                                STATE,
                                ICLOUD, MOBAPP, DEVICE_TYPE_ICONS,
                                TRACK, MONITOR, INACTIVE, TRACKING_MODE_DN,
                                NAME, DEVICE_TYPE_NAME,
                                ICLOUD_HORIZONTAL_ACCURACY, ICLOUD_VERTICAL_ACCURACY, ICLOUD_POSITION_TYPE,
                                ICLOUD_BATTERY_LEVEL, ICLOUD_DEVICE_CLASS, ICLOUD_DEVICE_STATUS, ICLOUD_LOW_POWER_MODE, ID,
                                FRIENDLY_NAME, PICTURE, ICON, ALERT,
                                LATITUDE, LONGITUDE, POSITION_TYPE,
                                LOCATION, LOCATION_SOURCE, TRACKING, NEAR_DEVICE_USED,
                                FROM_ZONE,
                                BATTERY_SOURCE, BATTERY_LEVEL, BATTERY_LEVEL_LOW,
                                BATTERY_ICLOUD, BATTERY_MOBAPP, BATTERY_LATEST,
                                BATTERY_STATUS_CODES, BATTERY_UPDATE_TIME,
                                BATTERY_CHARGING, BATTERY_CHARGING_DESC, BATTERY_LEVEL_LOW,
                                CHARGING_CHARGED, CHARGING_CHARGING,
                                CHARGING_UNKNOWN, CHARGING_LOW, CHARGING_NOTCHARGING,
                                MAX_DISTANCE,
                                WAZE_METHOD,
                                WENT_3KM,
                                DEVICE_STATUS, LOW_POWER_MODE, RAW_MODEL, MODEL, MODEL_DISPLAY_NAME,
                                LAST_UPDATE_TIME, LAST_UPDATE_DATETIME,
                                NEXT_UPDATE_TIME, NEXT_UPDATE_DATETIME,
                                LAST_LOCATED_SECS, LAST_LOCATED_TIME, LAST_LOCATED_DATETIME,
                                GPS, VERT_ACCURACY,
                                DEVICE_STATUS_CODES, DEVICE_STATUS_OFFLINE, DEVICE_STATUS_PENDING,
                                FRIENDLY_NAME, PICTURE, ICON, )
from .const_config      import (BADGE, TRIGGER, INTERVAL, INTERVAL_METHOD, ZONE, ZONE_DNAME,
                                ZONE_NAME, ZONE_FNAME, ZONE_DATETIME, ZONE_ENTER_SECS,
                                ZONE_EXIT_SECS, LAST_ZONE, LAST_ZONE_DNAME, LAST_ZONE_NAME,
                                LAST_ZONE_FNAME, LAST_ZONE_DATETIME, BATTERY, BATTERY_STATUS,
                                ZONE_DISTANCE, ZONE_DISTANCE_M, ZONE_DISTANCE_M_EDGE,
                                HOME_DISTANCE, CALC_DISTANCE, WAZE_DISTANCE, TRAVEL_TIME,
                                TRAVEL_TIME_MIN, TRAVEL_TIME_HHMM, ARRIVAL_TIME, DIR_OF_TRAVEL,
                                MOVED_DISTANCE, MOVED_TIME_FROM, MOVED_TIME_TO, LAST_UPDATE,
                                NEXT_UPDATE, LAST_LOCATED, INFO, GPS_ACCURACY, ALTITUDE,
                                CONF_TRACK_FROM_BASE_ZONE, CONF_TRACK_FROM_ZONES, CONF_LOG_ZONES,
                                CONF_FNAME, CONF_PICTURE, CONF_ICON, CONF_STAT_ZONE_FNAME,
                                CONF_DEVICE_TYPE, CONF_RAW_MODEL, CONF_MODEL,
                                CONF_MODEL_DISPLAY_NAME, CONF_APPLE_ACCOUNTS, CONF_APPLE_ACCT,
                                CONF_AADEV_NAME, CONF_APPLE_ACCT, CONF_MOBILE_APP_DEVICE,
                                CONF_SENSORS_MONITORED_DEVICES, CONF_TRACKING_MODE,
                                CONF_INZONE_INTERVAL, CONF_FIXED_INTERVAL, )
from .const_char        import (CIRCLE_STAR2, LTE, GTE, LT, GT, CIRCLE_X, DOT, RED_X, RARROW,
                                RED_STOP, RED_ALERT, CRLF_DOT, CRLF_HDOT, CLOCK_FACE,
                                YELLOW_WARNING, LINK, BLANK_SENSOR_FIELD, PLUS_MINUS, )

from .const_sensor      import (SENSOR_LIST_ZONE_NAME, SENSOR_ICONS, )
from .                  import device_fm_zone
from .tracking          import determine_interval as det_interval
from .startup           import restore_state
from .startup           import config_file
from .utils             import entity_io
from .utils             import entity_reg_util as er_util

from .utils.utils       import (instr, is_zone, isnot_zone, is_statzone, list_add, list_del,
                                is_empty, isnot_empty, is_running_in_event_loop, is_between,
                                circle_letter, format_gps, zone_dname, apple_user, apple_user_dev, )
from .utils.messaging   import (post_event, post_alert, post_error_msg,
                                post_greenbar_msg, clear_greenbar_msg, log_info_msg,
                                log_exception, log_debug_msg, log_error_msg,
                                post_internal_error, update_alert_sensor,_evlog, _log, )
from .utils.time_util   import (time_now_secs, secs_to_time, s2t, time_now, datetime_now,
                                secs_since, mins_since, secs_to, mins_to, secs_to_hhmm,
                                format_timer, format_secs_since, time_to_12hrtime,
                                secs_to_datetime,
                                format_age, format_time_age, format_age_hrs, )
from .utils.dist_util   import (gps_distance_m, gps_distance_km,
                                km_to_um, m_to_um, m_to_um_ft, )
from .utils.format      import (icon_circle, icon_box, )

#--------------------------------------------------------------------
from homeassistant.components.device_tracker import TrackerEntity
#from homeassistant.components.device_tracker.config_entry import TrackerEntity
from homeassistant.util import slugify
from collections        import OrderedDict
import traceback
import copy

#<><><><><><><><><><><><><><><><><><><><><><><><><><><><><><><><><><><>
# Stale location alert: alert when location age > max(floor, interval_secs * MULT), capped at MAX
STALE_ALERT_FLOOR_INZONE_SECS  = 120 * 60     # stationary in a zone, long gaps are normal
STALE_ALERT_FLOOR_AWAY_SECS    = 30 * 60      # away from a zone, tracking matters more
STALE_ALERT_INTERVAL_MULT      = 3
STALE_ALERT_MAX_SECS           = 4 * 3600

class iCloud3_Device(TrackerEntity):

    def __init__(self, devicename, conf_device):
        list_add(Gb.Devices, self)
        self.setup_time            = time_now()
        self.conf_device           = conf_device
        self.devicename            = devicename
        self.ha_device_id          = Gb.ha_device_id_x_devicename.get(devicename, '')
        self.fname                 = devicename.title()

        self.StatZone              = None    # The StatZone this Device is in or None if not in a StatZone
        self.AppleAcct             = None    # AppleAcct object for the Apple Account for this iCloud device

        self.FromZones_by_zone     = {}      # DeviceFmZones objects for the track_from_zones parameter for this Device
        self.FromZone_Home         = None    # DeviceFmZone object for the Home zone
        self.from_zone_names       = []      # List of the from_zones in the FromZones_by_zone dictionary
        self.only_track_from_home  = True    # Track from only Home  (True) or also track from other zones (False)
        self.FromZone_BeingUpdated = None    # DeviceFmZone object being updated in determine_interval for EvLog TfZ info
        self.FromZone_NextToUpdate = None    # Set to the DeviceFmZone when it's next_update_time is reached
        self.FromZone_TrackFrom    = None    # DeviceFmZone object for the Closest tfz - used to set the Device's sensors
        self.FromZone_LastIn       = None    # DeviceFmZone object the device was last in
        self.TrackFromBaseZone     = None    # DeviceFmZone of Home or secondary tracked from zone
        self.track_from_base_zone  = HOME    # Name of secondary tracked from base zone (normally Home)
        self.NearDevice            = None    # Device in the same location as this Device
        self.NearDeviceUsed        = None


        # Gb.Sensors_by_devicename is created in the Sensors platform in __init__. The Device object is
        # created in Startup Stage 3, also run in __init__. Since the Sensors platform can be run in a
        # different thread, we do not know which will finish first.
        #   -   If the Sensors platform is completed before the Device object is created,
        #       Gb.Sensors_by_devicename will exist by the time the Device is created and can be linked there.
        #   -   If the Device object is created before the Sensors are created, the Sensors need to be linked
        #       in the Sensors module.
        # Either:
        #   -   link the Sensors here if the Sensors for the device is available or
        #   -   Create an empty devicename field that will create the link to be filled in
        #       if the Device was created before the Sensors are available.
        if devicename not in Gb.DeviceTrackers_by_devicename:
            Gb.DeviceTrackers_by_devicename[devicename] = None
        self.DeviceTracker = Gb.DeviceTrackers_by_devicename[self.devicename]

        if devicename not in Gb.Sensors_by_devicename:
            Gb.Sensors_by_devicename[devicename]           = {}
            Gb.Sensors_by_devicename_from_zone[devicename] = {}
        self.Sensors           = Gb.Sensors_by_devicename[devicename]
        self.Sensors_from_zone = Gb.Sensors_by_devicename_from_zone[devicename]

        self.initialize()

        # # If Inactive, just set up a skeleton Device Object
        # if self.is_inactive:
        #     return

        self.initialize_sensors()

        self.configure_device(conf_device)
        self.initialize_track_from_zones()
        det_interval.determine_TrackFrom_zone(self)
        self._link_device_entities_sensor_device_tracker()

#....................................................................
    def __repr__(self):
        return f"⢸{self.devicename}⡇"

#------------------------------------------------------------------------------
    def initialize(self):
        self.devicename_verified          = False
        self.was_verified                 = False    # Indicates this is a valid and trackable Device

        # Operational variables
        self.device_type                  = self.conf_device[CONF_DEVICE_TYPE]
        self.raw_model                    = self.conf_device[CONF_RAW_MODEL]      # iPhone15,2
        self.model                        = self.conf_device[CONF_MODEL]      # iPhone
        self.model_display_name           = self.conf_device[CONF_MODEL_DISPLAY_NAME] # iPhone 14 Pro
        self.data_source                  = None
        self.tracking_status              = TRACKING_NORMAL
        self.tracking_mode                = self.conf_device[CONF_TRACKING_MODE]
        self.status_msg                   = {} # ConfigError msg for fields displayed on EvLog (start_ic3)
        self.alerts_by_alert_key          = {} # Items that will be added to the icloud3_alerts sensor

        # if self.is_inactive:
        #     return

        self.alert                        = ''
        self.last_data_update_secs        = time_now_secs()
        self.last_evlog_msg_secs          = time_now_secs()
        self.last_update_msg_secs         = time_now_secs()
        self.dist_from_zone_km_small_move_total = 0.0
        self.device_tracker_entity_ic3    = (f"{DEVICE_TRACKER}.{self.devicename}")
        self.last_zone                    = ''
        self.log_zones_filenames          = []              # Log Zone activity to a .csv file
        self.info_msg                     = ''
        self.went_3km                     = False
        self.near_device_group            = 0               # Devices witin 50m are in the same  tracking sync group
        self.near_device_distance         = 0.0             # Distance to the NearDevice device
        self.near_device_checked_secs     = 0               # When the nearby devices were last updated
        self.near_device_used             = ''
        self.near_device_msg              = ''              # Last Near Device message displayed in EvLog
        self.dist_apart_msg               = ''              # Distance to all other devices msg set in icloud3_main
        self.dist_apart_msg_by_devicename = {}              # Distance to all other devices msg set in icloud3_main
        self.dist_apart_msg2              = ''              # Distance to all other devices msg set in icloud3_main
        self.dist_apart_msg_by_devicename2= {}              # Distance to all other devices msg set in icloud3_main
        self.dist_to_devices_data         = []              # Near devices msg displayed in the det_interval.post_neary_devices_msg
        self.dist_to_devices_secs         = 0               # Near devices msg displayed in the det_interval.post_neary_devices_msg
        self.last_update_loc_secs         = 0               # Located secs from the device tracker entity update
        self.last_update_loc_time         = DATETIME_ZERO   # Located time from the device tracker entity update
        self.last_update_gps_accuracy     = 0
        self.passthru_zone                = ''
        self.passthru_zone_timer          = 0               # Timer (secs) when the passthru zone delay expires
        self.selected_zone_results        = []              # ZoneSelected, zone_selected, zone_selected_dist_m, zones_distance_list

        # Trigger & Update variables
        self.trigger                      = 'iCloud3'
        self.interval_secs                = 0
        self.interval_str                 = ''
        self.interval_method              = ''
        self.next_update_secs             = 0
        self.zone_enter_secs              = 0
        self.zone_enter_time              = HHMMSS_ZERO
        self.zone_enter_name              = ''
        self.zone_enter_dist_m            = -1
        self.zone_enter_trigger_info      = ''
        self.zone_exit_secs               = 0
        self.zone_exit_time               = HHMMSS_ZERO
        self.zone_exit_name               = ''
        self.zone_exit_dist_m             = -1
        self.zone_exit_trigger_info       = ''
        self.is_update_in_process         = False
        self.device_being_updated_retry_cnt = 0
        self.got_exit_trigger             = False
        self.is_outside_zone_no_exit_trigger = False
        self.moved_since_last_update_km   = 0

        # Fields used in iCloud initialization
        self.icloud_device_id        = ''     #       "
        self.icloud_person_id        = ''     # icloud person id that's a key into the Gb.Devices_by_person_id

        # StatZone fields
        self.statzone_latitude       = 0.0
        self.statzone_longitude      = 0.0
        self.statzone_timer          = 0
        self.statzone_dist_moved_km  = 0.0
        self.statzone_setup_secs     = 0     # Time the statzone was set up

        # iCloud3 configration fields
        self.conf_name               = ''
        self.conf_apple_acct_apple_id= ''
        self.moved_in_zone_m           = 0     # Newer iCloud data distance from the zone it left (icloud_data_handler.is_moved_in_zone)
        self.moved_in_zone_dname       = ''    # That zone's name
        self.moved_in_zone_loc_secs    = 0     # loc_data_secs that triggered the zone exit update
        self.conf_icloud_dname       = ''     # The iCloud famshr devicename parameter used to select the device's iCloud data
        self.conf_icloud_devicename  = ''     # slugified version of the dname value
        self.conf_icloud_device_id   = ''
        self.family_share_device     = False        # False=One of Apple acct owners devices, True=Family Share device
        self.conf_mobapp_fname       = ''

        # Device source
        self.primary_data_source     = ICLOUD
        self.is_data_source_ICLOUD   = True
        self.is_data_source_MOBAPP   = True
        self.verified_ICLOUD         = False
        self.verified_MOBAPP         = False

        # Device location & gps fields
        self.old_loc_cnt             = 0   # Number of old locations received from Apple in a row
        self.max_error_cycle_cnt     = 0   # Number of times the old loc interval retry  time has cycled
        self.old_loc_msg             = ''
        self.old_loc_threshold_secs  = 120
        self.is_gps_accuracy_poor    = False
        self.inzone_interval_secs    = 600
        self.fixed_interval_secs     = 0
        self.statzone_inzone_interval_secs = min(self.inzone_interval_secs, Gb.statzone_inzone_interval_secs)
        self.check_zone_exit_secs    = 0        # Time when a MobApp exited a zone and a non-MobApp was exit check was issued
        self.offline_secs            = 0        # Time the device went offline
        self.pending_secs            = 0        # Time the device went into a pending status (checked after authentication)
        self.dist_to_other_devices_secs = 0
        self.dist_to_other_devices   = {}       # A dict of other devices distances
        self.dist_to_other_devices2  = {}       # A dict of other devices distances
                                                # {devicename: [distance_m, gps_accuracy_factor, location_old_flag]}
        self.loc_time_updates_icloud = [HHMMSS_ZERO]       # History of update times from one results to the next
        self.loc_time_updates_mobapp = [HHMMSS_ZERO]       # History of update times from one results to the next
        self.loc_msg_icloud_mobapp_time = ''    # Time string the locate msg was displayed to prevent dup msgs (icl_data_handlr)
        self.dev_data_useable_chk_secs = 0      # The device data is checked several times during an update
        self.dev_data_useable_chk_results = []  # If this check is the same as the last one, return the previous results

        self.mobapp_statzone_action_msg_cnt = 0

        self.time_waze_calls         = 0.0

    #   # MobApp state variables
        self.mobapp_data_state             = NOT_SET
        self.mobapp_data_latitude          = 0.0
        self.mobapp_data_longitude         = 0.0
        self.mobapp_data_source_type       = ''
        self.mobapp_data_state_secs        = 0
        self.mobapp_data_state_time        = HHMMSS_ZERO
        self.mobapp_data_trigger_secs      = 0
        self.mobapp_data_trigger_time      = HHMMSS_ZERO
        self.mobapp_data_secs              = 0
        self.mobapp_data_time              = HHMMSS_ZERO
        self.mobapp_data_trigger           = NOT_SET

        self.mobapp_battery_level          = 0
        self.mobapp_battery_charging       = 0
        self.mobapp_battery_status         = UNKNOWN
        self.mobapp_battery_update_secs    = 0

        self._restore_state_reset_mobapp_items()

        self.zone_change_datetime          = DATETIME_ZERO
        self.zone_change_secs              = 0

        self.dev_data_battery_source       = ''     # Battery level source
        self.dev_data_battery_charging_source = ''  # Charging status source
        self.dev_data_battery_level        = 0
        self.dev_data_battery_charging     = 0
        self.dev_data_battery_status       = UNKNOWN
        self.dev_data_battery_update_secs  = 0
        self.dev_data_battery_level_last   = 0
        self.dev_data_battery_status_last  = UNKNOWN
        self.last_battery_msg_time         = ''
        self.last_battery_msg              = ''
        self.last_battery_msg_secs         = 0

        self.icloud_battery_level          = 0
        self.icloud_battery_charging       = 0
        self.icloud_battery_status         = UNKNOWN
        self.icloud_battery_update_secs    = 0

        self.battery_info                 = {ICLOUD: '', MOBAPP: ''}

        self.initialize_mobapp_device_tracker_entity_name()

        # Device MobApp message fields
        self.mobapp_request_loc_first_secs = 0    # Used for checking if alive and user request
        self.mobapp_request_loc_last_secs  = 0    # Used for checking if alive and user request
        self.mobapp_request_loc_cnt        = 0
        self.mobapp_request_loc_sent_secs  = 0    # Used for tracking in 5-sec loop when the data source is mobapp
        self.mobapp_request_loc_pending_secs = 0  # Use the response even if not moved (EvLog Locate or MobApp-only tracking)
        self.mobapp_request_sensor_update_secs = 0

        # MobApp state variables
        self.mobapp_data_gps_accuracy      = 0
        self.mobapp_data_vertical_accuracy = 0
        self.mobapp_data_altitude          = 0.0

        # MobApp Zone Enter/Exit variables
        self.mobapp_enter_zone_secs        = 0
        self.mobapp_enter_zone_time        = HHMMSS_ZERO
        self.mobapp_enter_zone_name        = ''
        self.mobapp_enter_zone_dist_m      = -1
        self.mobapp_enter_zone_trigger_info= ''
        self.mobapp_exit_zone_secs         = 0
        self.mobapp_exit_zone_time         = HHMMSS_ZERO
        self.mobapp_exit_zone_name         = ''
        self.mobapp_exit_zone_dist_m       = -1
        self.mobapp_exit_zone_trigger_info = ''

        # Mobile App data update control variables
        self.is_mobapp_monitored           = False
        self.is_mobapp_device_unavailable  = False
        self.invalid_error_cnt             = 0
        self.mobapp_data_invalid_error_cnt = 0
        self.was_mobapp_data_updated       = False
        self.mobapp_data_change_reason     = ''         # Why a state/trigger is causing an update
        self.mobapp_data_reject_reason     = ''         # Why a state/trigger was not updated
        self.mobapp_poor_gps_state_posted  = ''         # State whose 'State Changed' msg was posted with poor GPS
        self.mobapp_update_flag            = False
        self.last_mobapp_trigger           = ''

        # iCloud data update control variables
        self.is_force_icloud_update        = False      # Bypass all update needed checks and force an iCloud update
        self.is_aadevdata_useable     = False
        self.is_icloud_acct_error          = False      # An error occured from the iCloud account update request
        self.icloud_update_reason          = 'Trigger > Initial Locate'
        self.icloud_no_update_reason       = ''
        self.is_retry_icloud_update        = False       # Set to True for initial locate
        self.was_icloud_initial_locate_done = False

        # Final update control variables -
        self.can_update_sensors            = False       # The data is good and tracking can be updated
        self.update_sensors_error_msg      = ''          # Reason an error message will be displayed

        # Log zone activity variables
        self.log_zone                      = ''          # Zone entered that is being logged
        self.log_zone_enter_secs           = 0

        # Location Data from iCloud or the Mobile App
        self.dev_data_source             = NOT_SET          #icloud or mobapp data
        self.dev_data_fname              = ''
        self.dev_data_device_class       = 'iPhone'
        self.dev_data_device_status      = "Online"
        self.dev_data_device_status_code = 200
        self.dev_data_low_power_mode     = False

        self.loc_data_zone           = NOT_SET
        self.loc_data_latitude       = 0.0
        self.loc_data_longitude      = 0.0
        self.loc_data_altitude       = 0.0
        self.loc_data_vert_accuracy  = 0
        self.loc_data_position_type  = ''
        self.loc_data_gps_accuracy   = 0

        self.loc_data_secs           = 0
        self.loc_data_time           = HHMMSS_ZERO
        self.loc_data_datetime       = DATETIME_ZERO

        self.loc_data_isold          = False
        self.loc_data_ispoorgps      = False
        self.stale_data_alert_shown  = False

        self.loc_data_dist_moved_km  = 0.0
        self.loc_data_time_moved_from = DATETIME_ZERO
        self.loc_data_time_moved_to   = DATETIME_ZERO
        self.last_loc_data_time_gps   = "Initial Locate"

        self.sensor_prefix            = (f"sensor.{self.devicename}_")

        # Test variables used for saving the last value of a variable during debugging
        self.debug_save_number            = 0
        self.debug_save_string            = ''
        self.debug_save_list              = []
        self.debug_save_dict              = {}

#------------------------------------------------------------------------------
    def initialize_sensors(self):
        # device_tracker.[devicename] attributes for the Device

        self.attrs              = {}
        self.kwargs             = {}
        self.sensors            = {}
        self.sensors_icon       = {}
        self.sensor_badge_attrs = {}

        # Device related sensors
        self.sensors[DEVICE_TRACKER_STATE] = None
        self.sensors[NAME]               = ''
        self.sensors[PICTURE]            = ''
        self.sensors[ICON]               = 'mdi:account'
        self.sensors[BADGE]              = ''
        self.sensors[LOW_POWER_MODE]     = ''
        self.sensors[INFO]               = ''
        self.sensors[ALERT]              = ''

        self.sensors[BATTERY]            = 0
        self.sensors[BATTERY_STATUS]     = UNKNOWN
        self.sensors[BATTERY_SOURCE]     = ''
        self.sensors[BATTERY_UPDATE_TIME] = HHMMSS_ZERO
        self.sensors['mobapp_sensor-battery_level']  = ''
        self.sensors['mobapp_sensor-battery_status'] = ''

        # rc9 Added battery_icloud & battery_mobapp to display battery_info data
        self.sensors[BATTERY_ICLOUD]     = ''
        self.sensors[BATTERY_MOBAPP]     = ''
        self.sensors[BATTERY_LATEST]     = ''

        # Location related items
        self.sensors[GPS]                = (0, 0)
        self.sensors['last_gps']         = (0, 0)
        self.sensors[LATITUDE]           = 0.0
        self.sensors[LONGITUDE]          = 0.0
        self.sensors[GPS_ACCURACY]       = 0
        self.sensors[ALTITUDE]           = 0
        self.sensors[VERT_ACCURACY]      = 0
        self.sensors[LOCATION_SOURCE]    = ''             #icloud: icloud or mobapp
        self.sensors[NEAR_DEVICE_USED]   = ''
        self.sensors[TRIGGER]            = ''
        self.sensors[LAST_LOCATED_DATETIME] = DATETIME_ZERO
        self.sensors[LAST_LOCATED_TIME]     = HHMMSS_ZERO
        self.sensors[LAST_LOCATED]          = HHMMSS_ZERO

        self.sensors['dev_id']           = ''
        self.sensors[RAW_MODEL]          = ''
        self.sensors[MODEL]              = ''
        self.sensors[MODEL_DISPLAY_NAME] = ''
        self.sensors['host_name']        = ''
        self.sensors[POSITION_TYPE]      = ''
        self.sensors[DEVICE_STATUS]      = UNKNOWN
        self.sensors[TRACKING]           = ''
        self.sensors[DISTANCE_TO_DEVICES]= ''
        self.sensors[DISTANCE_TO_OTHER_DEVICES] = {}
        self.sensors[DISTANCE_TO_OTHER_DEVICES_DATETIME] = HHMMSS_ZERO

        # Sensors overlaid with DeviceFmZone sensors for nearest zone
        self.sensors[FROM_ZONE]             = ''
        self.sensors[INTERVAL]              = 0
        self.sensors[INTERVAL_METHOD]       = ''
        self.sensors[NEXT_UPDATE_DATETIME]  = DATETIME_ZERO
        self.sensors[NEXT_UPDATE_TIME]      = HHMMSS_ZERO
        self.sensors[NEXT_UPDATE]           = HHMMSS_ZERO
        self.sensors[LAST_UPDATE_DATETIME]  = DATETIME_ZERO
        self.sensors[LAST_UPDATE_TIME]      = HHMMSS_ZERO
        self.sensors[LAST_UPDATE]           = HHMMSS_ZERO
        self.sensors[TRAVEL_TIME]           = '0 secs'
        self.sensors[TRAVEL_TIME_MIN]       = '0 min'
        self.sensors[TRAVEL_TIME_HHMM]      = HHMM_ZERO
        self.sensors[ARRIVAL_TIME]          = ''
        self.sensors[ZONE_DISTANCE]         = 0.0
        self.sensors[ZONE_DISTANCE_M]       = 0.0
        self.sensors[ZONE_DISTANCE_M_EDGE]  = 0.0
        self.sensors[HOME_DISTANCE]         = 0.0
        self.sensors[MAX_DISTANCE]          = 0.0
        self.sensors[WENT_3KM]              = False
        self.sensors[WAZE_DISTANCE]         = 0.0
        self.sensors[WAZE_METHOD]           = ''
        self.sensors[CALC_DISTANCE]         = 0.0
        self.sensors[DIR_OF_TRAVEL]         = NOT_SET
        self.sensors[MOVED_DISTANCE]        = 0.0
        self.sensors[MOVED_TIME_FROM]       = DATETIME_ZERO
        self.sensors[MOVED_TIME_TO]         = DATETIME_ZERO

        # Zone related items
        self.sensors[ZONE]               = NOT_SET
        self.sensors[ZONE_DNAME]         = NOT_SET
        self.sensors[ZONE_FNAME]         = NOT_SET
        self.sensors[ZONE_NAME]          = NOT_SET
        self.sensors[ZONE_DATETIME]      = DATETIME_ZERO
        self.sensors[ZONE_ENTER_SECS]    = 0
        self.sensors[ZONE_EXIT_SECS]     = 0
        self.sensors[LAST_ZONE]          = NOT_SET
        self.sensors[LAST_ZONE_DNAME]    = NOT_SET
        self.sensors[LAST_ZONE_FNAME]    = NOT_SET
        self.sensors[LAST_ZONE_NAME]     = NOT_SET
        self.sensors[LAST_ZONE_DATETIME] = DATETIME_ZERO

        # Initialize the Device sensors[xxx] value from the restore_state file if
        # the sensor is in the file. Otherwise, initialize to this value. This will preserve
        # non-tracking sensors across restarts
        # self._restore_sensors_from_restore_state_file()

        self.sensors[DISTANCE_TO_OTHER_DEVICES] = {}
        self.sensors[DISTANCE_TO_OTHER_DEVICES_DATETIME] = HHMMSS_ZERO
        self.sensors[ALERT] = ''

        # Restore the sensors from restore file
        if (self.devicename in Gb.restore_state_devices
                and 'sensors' in Gb.restore_state_devices[self.devicename]):
            self.sensors.update(Gb.restore_state_devices[self.devicename].get('sensors', {}))
            self.restore_state_reset_other_items()

#------------------------------------------------------------------------------
    def initialize_mobapp_device_tracker_entity_name(self):
        self.mobapp = { DEVICE_TRACKER: '',
                        TRIGGER: '',
                        BATTERY_LEVEL: '',
                        BATTERY_STATUS: '',
                        NOTIFY: ''}

#------------------------------------------------------------------------------
    def _link_device_entities_sensor_device_tracker(self):
        # The DeviceTracker & Sensors entities are created before the Device object
        # using the configuration parameters. Cycle thru them now to set there
        # self.Device, device_id and area_id variables to this Device object.
        # This permits access to the sensors & attrs values.

        # Link the DeviceTracker-Device objects
        if Gb.DeviceTrackers_by_devicename[self.devicename]:
            self.DeviceTracker = Gb.DeviceTrackers_by_devicename[self.devicename]
            self.DeviceTracker.Device = self

        # Cycle through all sensors for this device.
        # Link the Sensor-Device objects to provide access the sensors dictionary
        # when they are updated.
        for Sensor in self.Sensors.values():
            Sensor.Device = self

        for sensor, Sensor in self.Sensors_from_zone.items():
            Sensor.Device = self

#------------------------------------------------------------------------------
    def configure_device(self, conf_device):

        # Configuration parameters
        # Change Monitored to tracked if primary data source is MOBAPP since
        # a monitored device only monitors the iCloud data and MobApp Data may be available
        self.tracking_mode        = conf_device.get(CONF_TRACKING_MODE, TRACK)
        self.sensors['dev_id']    = self.devicename
        self.evlog_button_prefix_icon = ''          # Character added to the fname in the EvLog (❗❌⚠️)
        self.evlog_button_suffix_icon = ''         # Character after the fname in the EvLog (🕓)

        self._initialize_data_source_fields(conf_device)
        self.initialize_non_tracking_config_fields(conf_device)
        self._validate_zone_parameters()

        self.raw_model            = conf_device.get(CONF_RAW_MODEL, self.device_type)  # iPhone15,2
        self.model                = conf_device.get(CONF_MODEL, self.device_type)      # iPhone
        self.model_display_name   = conf_device.get(CONF_MODEL_DISPLAY_NAME, self.device_type) # iPhone 14 Pro
        self.track_from_zones     = conf_device.get(CONF_TRACK_FROM_ZONES, [HOME]).copy()
        self.track_from_base_zone = conf_device.get(CONF_TRACK_FROM_BASE_ZONE, HOME)

        try:
            # Update tfz with master base zone, also remove Home zone if necessaryself.track_from_base_zone
            if (Gb.is_track_from_base_zone_used
                    and Gb.track_from_base_zone != HOME):
                self.track_from_base_zone = Gb.track_from_base_zone
                list_add(self.track_from_zones, self.track_from_base_zone)
                if Gb.track_from_home_zone is False:
                    list_del(self.track_from_zones, HOME)
            else:
                self.track_from_base_zone = conf_device[CONF_TRACK_FROM_BASE_ZONE]
                if self.track_from_base_zone == HOME:
                    list_add(self.track_from_zones, HOME)

            # Put it at the end of the track-from list
            if self.track_from_base_zone != self.track_from_zones[-1]:
                list_del(self.track_from_zones, self.track_from_base_zone)
                list_add(self.track_from_zones, self.track_from_base_zone)

        except Exception as err:
            log_exception(err)

#------------------------------------------------------------------------------
    # UNUSED (10/31/2026) - not called anywhere. Commented out, delete after v3.8.0
    # def _extract_devicename(self, device_field):
    #     # The xxx_device field will contain a '>' if it is a valid devicename that will be used
    #     if instr(device_field, '>'):
    #         device_name = device_field.split(' >')[0].strip()
    #     elif device_field.startswith('Select'):
    #         device_name = ''
    #     else:
    #         device_name = device_field

    #     return device_name

#------------------------------------------------------------------------------
    def initialize_non_tracking_config_fields(self, conf_device):
        '''
        Set the device's fields to the configuration for fields not related to device
        selection, data source, track_from zones or tracking related fields that require
        an iCloud3 restart

        DEVICE_NON_TRACKING_FIELDS =   [CONF_FNAME, CONF_PICTURE, CONF_DEVICE_TYPE, CONF_INZONE_INTERVAL,
                                        CONF_FIXED_INTERVAL, CONF_LOG_ZONES,
                                        CONF_AWAY_TIME_ZONE_1_OFFSET, CONF_AWAY_TIME_ZONE_1_DEVICES,
                                        CONF_AWAY_TIME_ZONE_2_OFFSET, CONF_AWAY_TIME_ZONE_2_DEVICES]
        '''

        self.fname                = conf_device.get(CONF_FNAME, self.devicename.title())
        Gb.name_x_devicename[self.devicename] = self.fname
        Gb.name_x_devicename[self.fname]      = self.devicename

        self.sensors[NAME]        = self.fname_devicename
        self.sensors['host_name'] = self.fname

        self.sensor_badge_attrs[FRIENDLY_NAME] = self.fname
        self.sensor_badge_attrs[ICON]          = conf_device.get(CONF_ICON, 'mdi:account')

        picture = conf_device.get(CONF_PICTURE, 'None')
        if picture == 'None':
            self.sensors[PICTURE] = ''

        else:
            picture = picture.replace('www/', '/local/')
            if picture.startswith('/local') is False:
                picture = f"/local/{picture}"
            self.sensors[PICTURE] = picture
            self.sensor_badge_attrs[PICTURE] = picture

        self.sensors[ICON]        = conf_device.get(CONF_ICON, 'mdi:account')
        self.inzone_interval_secs = conf_device.get(CONF_INZONE_INTERVAL, 30) * 60
        self.statzone_inzone_interval_secs = min(self.inzone_interval_secs, Gb.statzone_inzone_interval_secs)
        self.fixed_interval_secs  = conf_device.get(CONF_FIXED_INTERVAL, 0) * 60
        self.device_type          = conf_device.get(CONF_DEVICE_TYPE, 'iphone')
        self.log_zones            = conf_device.get(CONF_LOG_ZONES, ['none'])

        self.away_time_zone_offset = 0
        if 'all' in Gb.away_time_zone_1_devices:
            list_add(Gb.away_time_zone_1_devices, self.devicename)
        elif 'all' in Gb.away_time_zone_2_devices:
            list_add(Gb.away_time_zone_2_devices, self.devicename)

        if self.devicename in Gb.away_time_zone_1_devices:
            self.away_time_zone_offset = Gb.away_time_zone_1_offset
        elif self.devicename in Gb.away_time_zone_2_devices:
            self.away_time_zone_offset = Gb.away_time_zone_2_offset
        if self.away_time_zone_offset != 0:
            self.set_button_suffix_icon(CLOCK_FACE)

#--------------------------------------------------------------------
    def _initialize_data_source_fields(self, conf_device):

        if conf_device.get(CONF_AADEV_NAME, 'None') != 'None':
            self.conf_apple_acct_apple_id = conf_device.get(CONF_APPLE_ACCT, '')
            self.conf_icloud_dname        = conf_device.get(CONF_AADEV_NAME, '')
            self.conf_icloud_devicename   = slugify(self.conf_icloud_dname)

        if self.conf_apple_acct_apple_id:
            apple_id_devs = Gb.Devices_by_apple_id.get(self.conf_apple_acct_apple_id, [])
            Gb.Devices_by_apple_id[self.conf_apple_acct_apple_id] = list_add(apple_id_devs, self)

        self. initialize_mobapp_device_tracker_entity_name()
        self.mobapp[DEVICE_TRACKER] = conf_device[CONF_MOBILE_APP_DEVICE]

        self.is_data_source_ICLOUD = Gb.conf_data_source_ICLOUD and self.conf_icloud_dname != ''
        self.is_data_source_MOBAPP = Gb.conf_data_source_MOBAPP and self.is_mobapp_device_used

        # Set primary data source
        if self.is_data_source_ICLOUD:
            self.primary_data_source = ICLOUD
        elif self.is_data_source_MOBAPP:
            self.primary_data_source = MOBAPP
            if self.is_monitored:
                self.tracking_mode = TRACK
        else:
            self.primary_data_source = None


#--------------------------------------------------------------------
    def initialize_track_from_zones(self):
        '''
        Cycle through each track_from_zones zone.
            - Validate the zone name
            - Create the DeviceFmZones object
            - Set up the global variables with the DeviceFmZone objects
        '''
        try:
            try:
                old_FromZones_by_zone = self.FromZones_by_zone.copy()
            except Exception as err:
                log_exception(err)
                old_FromZones_by_zone = {}

            self.FromZones_by_zone = {}

            # Validate the zone in the config parameter. If valid, get the Zone object
            # and add to the device's FromZones_by_zone object list
            if self.track_from_zones == [] or self.track_from_zones == '':
                self.track_from_zones = [HOME]

            # Reuse current DeviceFmZones if it exists.
            #track_from_zones = self.track_from_zones.copy()
            for zone in self.track_from_zones.copy():
                Zone = Gb.Zones_by_zone[zone]
                if Zone.passive:
                    idx = self.track_from_zones.index(zone)
                    self.track_from_zones[idx] = f"{LTE}{zone}-Passive{GTE}"
                    continue

                if zone in old_FromZones_by_zone:
                    FromZone = old_FromZones_by_zone[zone]
                    FromZone.__init__(self, zone)

                else:
                    FromZone = device_fm_zone.iCloud3_DeviceFmZone(self, zone)

                self.FromZones_by_zone[zone] = FromZone

                self._restore_sensors_from_restore_state_file(zone, FromZone)

                if zone not in Gb.TrackedZones_by_zone:
                    Gb.TrackedZones_by_zone[zone] = Gb.Zones_by_zone[zone]

                if zone == self.track_from_base_zone:
                    self.FromZone_Home         = FromZone
                    self.FromZone_LastIn       = FromZone
                    self.FromZone_BeingUpdated = FromZone
                    self.FromZone_NextToUpdate = FromZone
                    self.FromZone_TrackFrom    = FromZone
                    self.TrackFromBaseZone     = FromZone

                FromZone.zone_dist_km = FromZone.sensors[ZONE_DISTANCE]

            # Set a list of tracked from zone names to make it easier to get them later
            self.from_zone_names = [k for k in self.FromZones_by_zone.keys()]
            self.only_track_from_home = (len(self.FromZones_by_zone) == 1)

        except Exception as err:
            log_exception(err)

#--------------------------------------------------------------------
    def _validate_zone_parameters(self):
        '''
        See if there is an unknown zone in track from zones or log zone activity
        parameters. If one is found, remove it and update the Device's configuration
        '''
        invalid_zone_msg = ''
        tfz_zones = lza_zones = tfbz_zone = ''

        # Check track-from-zones
        if self.conf_device[CONF_TRACK_FROM_ZONES] in ['', []]:
            self.conf_device[CONF_TRACK_FROM_ZONES] = [HOME]
            tfz_zones += "Initialized"
        for zone in self.conf_device[CONF_TRACK_FROM_ZONES].copy():
            if zone not in Gb.HAZones_by_zone:
                tfz_zones += f"{zone}, "
                self.conf_device[CONF_TRACK_FROM_ZONES] = list_del(self.conf_device[CONF_TRACK_FROM_ZONES], zone)

        # Check log-zone-activity
        if (self.conf_device[CONF_LOG_ZONES] in ['', []]
                or (len(self.conf_device[CONF_LOG_ZONES]) == 1
                    and self.conf_device[CONF_LOG_ZONES][0].startswith('name-'))):
            self.conf_device[CONF_LOG_ZONES] = self.log_zones = ['none']

        for zone in self.conf_device[CONF_LOG_ZONES].copy():
            if zone.startswith('name-') or zone == 'none':
                continue
            if zone not in Gb.HAZones_by_zone:
                lza_zones += f"{zone}, "
                self.conf_device[CONF_LOG_ZONES] = list_del(self.conf_device[CONF_LOG_ZONES], zone)

        #Check Track from base zone
        if self.conf_device[CONF_TRACK_FROM_BASE_ZONE] not in Gb.Zones_by_zone:
            tfbz_zone += f"{zone}"
            invalid_zone_msg += f"{CRLF_HDOT}Track-from-base-Home zone setting"
            self.conf_device[CONF_TRACK_FROM_BASE_ZONE] = HOME

        if lza_zones or tfz_zones or tfbz_zone:
            config_file.write_icloud3_configuration_file()

            self.set_button_prefix_icon(RED_ALERT)

            alert_msg = (f"{EVLOG_ALERT}CONFIGURATION PARAMETER ERROR > "
                        f"Unknown zones have been removed from the Device's "
                        f"configuration parameters. Verify these parameters "
                        f"on the Configure Settings > Update Device screen."
                        f"{CRLF_DOT}{self.fname_devicename}")
            zone_msg = ""
            if lza_zones:
                zone_msg = f"{CRLF_HDOT}Log Zone Activity ({lza_zones}), "
            if tfz_zones:
                zone_msg = f"{CRLF_HDOT}Track From Zone ({tfz_zones}), "
            if tfbz_zone:
                zone_msg = f"{CRLF_HDOT}Track From Base Home Zone ({tfbz_zone})"
            alert_msg += zone_msg
            post_event(alert_msg)
            log_error_msg(  f"ICLOUD3 ERROR > Unknown Zone removed from device parameter. "
                            f"Device-{self.fname_devicename}, {zone_msg}")

#--------------------------------------------------------------------
    def remove_zone_from_settings(self, zone):
        '''
        Remove a zone from the device's zone parameters"
            - track from zone
            - log zone activity
            - primary home zone
        '''
        try:
            if (zone == HOME
                    or Gb.is_icloud3_startup_inprocess):
                return

            was_config_file_updated = False
            if zone in self.track_from_zones:
                was_config_file_updated = True
                self.track_from_zones = list_del(self.track_from_zones, zone)
                self.from_zone_names = self.track_from_zones
                self.conf_device[CONF_TRACK_FROM_ZONES] = self.track_from_zones
                if zone in self.FromZones_by_zone:
                    del self.FromZones_by_zone[zone]

                if (self.conf_device[CONF_TRACK_FROM_ZONES] == []
                        or HOME not in self.conf_device[CONF_TRACK_FROM_ZONES]):
                    was_config_file_updated = True
                    self.track_from_base_zone = HOME
                    self.conf_device[CONF_TRACK_FROM_ZONES] = [HOME]

                # Cycle through the zones that are no longer tracked from for the device, then cycle
                # through the Device's sensor list and remove all track_from_zone sensors ending with
                # that zone.
                device_tfz_sensors = Gb.Sensors_by_devicename_from_zone.get(self.devicename, [])
                for sensor, Sensor in device_tfz_sensors.items():
                    devicename_sensor = f"{self.devicename}_{sensor}"
                    if (sensor.endswith(f"_{zone}")
                            and devicename_sensor in Gb.Sensors_by_devicename_sensor):
                        er_util.remove_sensor(f"sensor.{devicename_sensor}")

            # Update log_zone_activity zone
            if zone in self.log_zones:
                was_config_file_updated = True
                self.log_zones = list_del(self.log_zones, zone)
                self.conf_device[CONF_LOG_ZONES] = list_del(self.conf_device[CONF_LOG_ZONES], zone)
                if len(self.conf_device[CONF_LOG_ZONES]) <= 1:
                    self.conf_device[CONF_LOG_ZONES] = ['none']

            # Update track_from_base_home_zone, set back to Home
            if (self.track_from_base_zone == zone
                    or self.conf_device[CONF_TRACK_FROM_BASE_ZONE] not in Gb.Zones_by_zone):
                was_config_file_updated = True
                self.track_from_base_zone = HOME
                self.conf_device[CONF_TRACK_FROM_BASE_ZONE] = HOME

            if was_config_file_updated:
                config_file.write_icloud3_configuration_file()

        except Exception as err:
            log_exception(err)

#--------------------------------------------------------------------
    def _restore_sensors_from_restore_state_file(self, zone=None, FromZone=None):
        '''
        Restore the Device's sensor values and the Device's DeviceFmZone track from zone sensors
        from the restore_state configuration file
        '''
        if self.devicename not in Gb.restore_state_devices:
            return

        try:
            if FromZone:
                FromZone.sensors.update(Gb.restore_state_devices[self.devicename]['from_zone'][zone])
            else:
                self.sensors.update(Gb.restore_state_devices[self.devicename].get('sensors', {}))

        except Exception as err:
            log_exception(err)
            pass

#--------------------------------------------------------------------
    # UNUSED (10/31/2026) - not called anywhere. Commented out, delete after v3.8.0
    # def update_conf_device_fields(self, updated_fields: dict):
    #     '''
    #     Update the Gb.conf_device parameters for the device. This is used to update
    #     the device configuration from modules other than config_flow.

    #     updated_fields - Dictionary of the fields to be updated
    #                         {CONF_TRACKING_MODE: INACTIVE, parm2: value2}

    #     1. entity_reg_utils - Update the tracking mode to inactive
    #     '''

    #     self.conf_device.update(updated_fields)

    #     idx = Gb.conf_devices_idx_by_devicename[self.devicename]
    #     Gb.conf_devices[idx] = self.conf_device
    #     log_info_msg(   f"{self.devicename} > Update Configuration, "
    #                     f"Parameters-{updated_fields}")

    #     config_file.write_icloud3_configuration_file()

#--------------------------------------------------------------------
    @property
    def fname_devicename(self):
        return (f"{self.fname} ({self.devicename})")

    @property
    def devicename_fname(self):
        return (f"{self.devicename} ({self.fname})")

    @property
    def devtype_fname(self):
        return DEVICE_TYPE_NAME(self.device_type)

    @property
    def fname_devtype(self):
        if instr(self.fname, DEVICE_TYPE_NAME(self.device_type)):
            return self.fname

        return (f"{self.fname} "
                f"({DEVICE_TYPE_NAME(self.device_type)})")

    @property
    def _apple_user_name(self):
        try:
            return apple_user_dev(self.conf_apple_acct_apple_id, self.fname)
        except:
            return ''

    @property
    def conf_apple_acct_apple_user(self):
        try:
            return apple_user(self.conf_apple_acct_apple_id)
        except:
            return ''

    @property
    def conf_apple_acct_apple_user_name(self):
        try:
            return apple_user_dev(self.conf_apple_acct_apple_id, self.fname)
        except:
            return ''

    @property
    def device_id8_icloud(self):
        if self.icloud_device_id:
            return f"#{self.icloud_device_id[:8]}"
        return 'None'

    @property
    def tracking_mode_fname(self, track_fname=False):
        if self.tracking_mode == TRACK and track_fname is False:
            return ''
        else:
            return f", {TRACKING_MODE_DN[self.tracking_mode]}"

    # UNUSED (10/31/2026) - not called anywhere. Commented out, delete after v3.8.0
    # def is_statzone_name(self, zone_name):
    #     return zone_name in Gb.StatZones_by_zone

    @property
    def AADev_icloud(self):
        if self.AppleAcct:
            return self.AppleAcct.AADev_by_device_id.get(self.icloud_device_id)

        return None

    def device_model(self):
        return f"{self.device_type}"

    @property
    def is_mobapp_device_used(self):
        '''
        A MobApp device is assigned to this Device. A Device without one has the
        conf_device value 'None' (a string), not ''. Startup replaces the conf value
        with the 'device_tracker.xxx' entity_id when the MobApp device is found.
        '''
        return self.mobapp[DEVICE_TRACKER] not in ('', 'None', None)

    @property
    def mobapp_device_trkr_entity_id_fname(self):
        return (f"{self.mobapp[DEVICE_TRACKER].replace(DEVICE_TRACKER_DOT, '')}")

    @property
    def FromZone(self, Zone):
        return (f"{self.devicename}:{Zone.zone}")

    @property
    def was_state_changed(self):
        return (self.sensors[ZONE] != self.loc_data_zone)

    @property
    def sensor_zone(self):
        return self.sensors[ZONE]

    @property
    def loc_data_zone_fname(self):
        return zone_dname(self.loc_data_zone)

    @property
    def loc_data_time_gps(self):
        time_msg = self.loc_data_time
        if self.loc_data_gps_accuracy > Gb.gps_accuracy_threshold*.75:
            time_msg += (f"/±{self.loc_data_gps_accuracy:.0f}m")
        return time_msg

    @property
    def mobapp_data_time_gps(self):
        if secs_since(self.mobapp_data_secs) >= 10800:
            return f"{format_age_hrs(self.mobapp_data_secs)}"

        time_msg = time_to_12hrtime(self.mobapp_data_time)
        if self.mobapp_data_gps_accuracy > Gb.gps_accuracy_threshold*.75:
            time_msg += f"/±{self.mobapp_data_gps_accuracy:.0f}m"
        return time_msg

    @property
    def device_status(self):
        return f"{self.dev_data_device_status}/{self.dev_data_device_status_code}"

    @property
    def device_status_msg(self):
        return ( f"{DEVICE_STATUS_CODES.get(self.dev_data_device_status_code, UNKNOWN)}/"
                f"{self.dev_data_device_status_code}")

    @property
    def loc_data_fgps(self):
        gps_msg = format_gps(   self.loc_data_latitude, self.loc_data_longitude,
                                self.loc_data_gps_accuracy)
        if self.loc_data_position_type in ['', UNKNOWN]:
            return f"{gps_msg}"
        return f"{gps_msg}, Src-{self.loc_data_position_type}"


    @property
    def mobapp_data_fgps(self):
        return format_gps(self.mobapp_data_latitude, self.mobapp_data_longitude, self.mobapp_data_gps_accuracy)

    @property
    def loc_data_gps(self):
        return (self.loc_data_latitude, self.loc_data_longitude)

    @property
    def mobapp_data_gps(self):
        return (self.mobapp_data_latitude, self.mobapp_data_longitude)

    @property
    def log_zones_filename(self):
        ''' Return the  Log zone activity filename zone/device part '''
        if 'name-zone' in self.log_zones:
            return f"{self.log_zone}"
        elif 'name-device' in self.log_zones:
            return f"{self.devicename}"
        elif 'name-device-zone' in self.log_zones:
            return f"{self.devicename}-{self.log_zone}"
        elif 'name-zone-device' in self.log_zones:
            return f"{self.log_zone}-{self.devicename}"
        else:
            return f"{self.log_zone}"

    @property
    def log_zones_filename_fname(self):
        ''' Return the  Log zone activity  display as filename zone/device part '''
        if 'name-zone' in self.log_zones:
            return f"[{self.log_zone}]"
        elif 'name-device' in self.log_zones:
            return f"[{self.devicename}]"
        elif 'name-device-zone' in self.log_zones:
            return f"[{self.devicename}]-[{self.log_zone}]"
        elif 'name-zone-device' in self.log_zones:
            return f"[{self.log_zone}]-[{self.devicename}]"
        else:
            return f"[{self.log_zone}]"

    #--------------------------------------------------------------------
    @property
    def format_battery_level(self):
        return f"{self.dev_data_battery_level}%"

    @property
    def format_battery_status(self):
        return self.dev_data_battery_status

    @property
    def format_battery_status_source(self):
        return (f"{self.format_battery_status} ({self.dev_data_battery_source})")

    @property
    def format_battery_level_status_source(self):
        return f"{self.format_battery_level}, {self.format_battery_status_source}"

    @property
    def format_battery_time(self):
        return secs_to_datetime(self.dev_data_battery_update_secs)

#--------------------------------------------------------------------
    @property
    def data_source_fname(self):
        return self.data_source

    # is_dev_data_source properties
    @property
    def is_dev_data_source_NOT_SET(self):
        return self.dev_data_source == NOT_SET

    @property
    def is_dev_data_source_SET(self):
        return self.dev_data_source != NOT_SET

    @property
    def is_dev_data_source_ICLOUD(self):
        return self.dev_data_source == ICLOUD

    @property
    def is_dev_data_source_MOBAPP(self):
        return self.dev_data_source in [MOBAPP]

    @property
    def no_location_data(self):
        return self.loc_data_latitude == 0.0 or self.loc_data_longitude == 0.0

    # is_xxx other properties
    @property
    def is_tracked(self):
        return self.tracking_mode == TRACK and self.isnot_disabled

    @property
    def is_monitored(self):
        return self.tracking_mode == MONITOR and self.isnot_disabled

    @property
    def is_inactive(self):
        return self.tracking_mode == INACTIVE or self.is_disabled

    @property
    def isnot_inactive(self):
        return (not self.is_inactive)

    @property
    def is_disabled(self):
        return self.devicename in Gb.ha_disabled_by_by_devicename

    @property
    def isnot_disabled(self):
        return self.devicename not in Gb.ha_disabled_by_by_devicename

    # UNUSED (10/31/2026) - not called anywhere. Commented out, delete after v3.8.0
    # def monitor_evlog_display_event_msg(self, event_text):
    #     '''
    #     ----> Keeping this test to filter monitored device records
    #     ----> filters the unwanted events but it causes a problem
    #     ----> changing the EvLog display from one monitored device to another
    #     ----> The display will not refresh to display the newly selected
    #     ---> device without first selecting a tracked device.
    #     '''
    #     try:
    #         if self.is_monitored is False:
    #             return True

    #         if event_text[:3] in EVLOG_UPDATE_BARS:
    #             return False

    #         if (instr(event_text, 'Battery')
    #                 or instr(event_text, 'Near Devices')):
    #             return True

    #         if event_text.startswith('^'):
    #             return True

    #         if 'md_location_senors' in Gb.conf_sensors[CONF_SENSORS_MONITORED_DEVICES]:
    #             return True

    #     except Exception as err:
    #         log_exception(err)

    #     return False

    @property
    def is_online(self):
        return not self.is_offline

    @property
    def is_offline(self):
        '''
        Returns True/False if the device is offline based on the device_status
        Return False if there is no GPS location so the old location will be processed,
            it was located in the last 5-mins or it is not a 201/offline code
        '''
        if (self.no_location_data
                or (self.dev_data_device_status_code == DEVICE_STATUS_OFFLINE
                    and mins_since(self.loc_data_secs) > 5)):
            self.dev_data_device_status      = "Offline"
            self.dev_data_device_status_code = 201
            self.offline_secs                = time_now_secs()
            return True
        return False

    @property
    def is_pending(self):
        ''' Returns True/False if the device is pending based on the device_status '''
        return (self.dev_data_device_status in DEVICE_STATUS_PENDING)

    @property
    def is_using_mobapp_data(self):
        ''' Return True/False if using MobApp data '''
        return self.dev_data_source == MOBAPP

    @property
    def track_from_other_zone_flag(self):
        ''' Returns True if tracking from multiple zones '''
        return (len(self.FromZones_by_zone) > 1)

    @property
    def located_secs_plus_5(self):
        ''' timestamp (secs) plus 5 secs for next cycle '''
        return (self.loc_data_secs)     # + 5)

    @property
    def is_approaching_tracked_zone(self):
        '''
        Determine if the Device is going towards a tracked zone, is within 1km of
        the zone, on a 15-sec inerval and the location is older than 15-secs.
        When this occurs, we want to refresh the location or set the old
        location threshold to 15-secs.
        '''
        if self.FromZone_TrackFrom:
            if (secs_to(self.next_update_secs) <= 15
                    and secs_since(self.loc_data_secs) > 15
                    and self.FromZone_TrackFrom.is_going_towards
                    and self.went_3km):
                return True
        return False

    @property
    def is_tracking_from_home(self):
        return self.FromZone_TrackFrom.from_zone == HOME

#----------------------------------------------------------------------------
    def set_button_prefix_icon(self, char=None):
        if char is None: char = ''

        if self.evlog_button_prefix_icon != char:
            self.evlog_button_prefix_icon = char

            Gb.EvLog.update_fnames_by_devicename(self)
            Gb.EvLog.display_user_message('')
        return

#----------------------------------------------------------------------------
    def set_button_suffix_icon(self, char=None, add_char=False, remove_char=False):
        if char is None:
            self.evlog_button_suffix_icon = ''

        elif remove_char:
            self.evlog_button_suffix_icon = self.evlog_button_suffix_icon.replace(char, '')

        elif char and instr(self.evlog_button_suffix_icon, char):
            return

        elif add_char:
            self.evlog_button_suffix_icon += char

        else:
            self.evlog_button_suffix_icon = char

        Gb.EvLog.update_fnames_by_devicename(self)
        Gb.EvLog.display_user_message('')

#--------------------------------------------------------------------
    def update_location_gps_accuracy_status(self):
        if self.no_location_data or self.is_offline:
            self.loc_data_isold     = True
            self.loc_data_ispoorgps = False
            self.is_aadevdata_useable = False
        elif self.is_aadevdata_useable or self.loc_data_secs == 0:
            self.loc_data_isold     = False
            self.loc_data_ispoorgps = False
        else:
            self.loc_data_isold     = (secs_since(self.loc_data_secs) > self.old_loc_threshold_secs + 5
                                            or self.is_offline)
            self.loc_data_ispoorgps = (self.loc_data_gps_accuracy > Gb.gps_accuracy_threshold)
            self.is_aadevdata_useable = (self.loc_data_isold is False
                                                    and self.loc_data_ispoorgps is False)

        # Display an OFFLINE indicator (same NEXT_UPDATE/alert-sensor
        # mechanism pause_tracking() already uses for an internet outage)
        # once the location data is stale, without touching device_tracker's
        # own state/availability. loc_data_secs == 0 means this device has
        # never had a fix at all yet - a different, pre-existing condition,
        # not "went stale after working" - so it's excluded here.
        # Only check when the interval > 1-min, a short interval (driving, approaching a
        # zone, the first error retries) uses a small old loc threshold and the alert
        # would be displayed for a location that is only a minute old
        if (self.loc_data_isold and self.stale_data_alert_shown is False
                and self.is_tracked
                and self.interval_secs > 60
                and Gb.is_icloud3_startup_inprocess is False
                and self.loc_data_secs > 0
                and secs_since(self.loc_data_secs) > self.stale_alert_secs
                and self.is_tracking_paused is False):
            self.stale_data_alert_shown = True
            self.write_ha_sensor_state(NEXT_UPDATE, f"{YELLOW_WARNING}OLD LOC")
            update_alert_sensor(Source=self, name=self.fname, error='stale_location',
                                alert_msg=( f"{self.fname} > No location data since "
                                            f"{format_time_age(self.loc_data_secs)}"))

        elif self.stale_data_alert_shown and self.loc_data_isold is False:
            self.stale_data_alert_shown = False
            update_alert_sensor(Source=self, name=self.fname, error='stale_location', clear=True)

#--------------------------------------------------------------------
    @property
    def stale_alert_secs(self):
        """ Location age (secs) after which the stale data alert is displayed:
            max(state-dependent floor, interval * multiplier), capped at the maximum """
        floor_secs = (STALE_ALERT_FLOOR_INZONE_SECS if self.isin_zone
                                                    else STALE_ALERT_FLOOR_AWAY_SECS)
        return min(max(floor_secs, self.interval_secs * STALE_ALERT_INTERVAL_MULT),
                   STALE_ALERT_MAX_SECS)

    @property
    def is_mobapp_data_good(self):
        return not self.is_mobapp_data_old

    @property
    def is_mobapp_data_old(self):
        return secs_since(self.mobapp_data_secs) > self.old_loc_threshold_secs

    @property
    def is_location_old_or_gps_poor(self):
        self.update_location_gps_accuracy_status()
        return (self.loc_data_isold or self.loc_data_ispoorgps)

    @property
    def is_location_old_and_gps_poor(self):
        self.update_location_gps_accuracy_status()
        return (self.loc_data_isold and self.loc_data_ispoorgps)

    @property
    def is_location_gps_good(self):
        self.update_location_gps_accuracy_status()
        return (self.loc_data_isold is False and self.loc_data_ispoorgps is False)

    @property
    def is_location_old(self):
        self.update_location_gps_accuracy_status()
        return self.loc_data_isold

    @property
    def is_location_good(self):
        return not self.is_location_old

    @property
    def is_gps_poor(self):
        self.update_location_gps_accuracy_status()
        return self.loc_data_ispoorgps

    @property
    def is_gps_good(self):
        return not self.is_gps_poor

    @property
    def is_next_update_overdue(self):
        return (secs_since(self.next_update_secs) > 60)

#--------------------------------------------------------------------
    @property
    def loc_data_age(self):
        ''' timestamp(secs) --> age (secs ago)'''
        return (secs_since(self.loc_data_secs))

    @property
    def loc_data_time_age(self):
        ''' timestamp (secs) --> hh:mm:ss (secs ago)'''
        return self.loc_data_12hrtime_age

    @property
    def loc_data_time_utc(self):
        ''' timestamp (secs) --> hh:mm:ss'''
        return (secs_to_time(self.loc_data_secs))

    @property
    def loc_data_12hrtime_age(self):
        ''' location time --> 12:mm:ss (secs ago)'''
        return (f"{time_to_12hrtime(self.loc_data_time)} "
                f"({format_timer(self.loc_data_age)} ago)")

#--------------------------------------------------------------------
    @property
    def isnot_set(self):
        return (self.sensors[ZONE] == NOT_SET)

    @property
    def isin_zone(self):
        return (self.loc_data_zone not in NOT_HOME_ZONES)

    @property
    def isin_zone_home(self):
        return (self.loc_data_zone == HOME)

    @property
    def isin_tf_zone(self):
        return (self.isin_zone_home is False and self.loc_data_zone in self.from_zone_names)

    @property
    def isnotin_zone(self):
        return (self.loc_data_zone in NOT_HOME_ZONES)

    @property
    def isnotin_zone_or_statzone(self):
        return (self.loc_data_zone in NOT_HOME_ZONES and self.StatZone is None)

    @property
    def isin_zone_mobapp_state(self):
        return (self.mobapp_data_state not in NOT_HOME_ZONES)

    @property
    def isnotin_zone_mobapp_state(self):
        return (self.mobapp_data_state in NOT_HOME_ZONES)

    @property
    def is_tracking_from_another_zone(self):
        return (self.sensors[FROM_ZONE] and self.sensors[FROM_ZONE] not in [NOT_SET, HOME])

    @property
    def wasin_zone(self):
        return (self.sensors[ZONE] not in NOT_HOME_ZONES)

    @property
    def wasnotin_zone(self):
        return (self.sensors[ZONE] in NOT_HOME_ZONES)

    @property
    def is_statzone_trigger_reached(self):
        return self.icloud_update_reason.startswith('Stationary')

#--------------------------------------------------------------------
    @property
    def isin_nonstatzone(self):
        return (self.isin_zone and self.isnotin_statzone)

    @property
    def isin_statzone(self):
        return self.StatZone is not None

    @property
    def isnotin_statzone(self):
        return self.StatZone is None

    @property
    def wasin_statzone(self):
        return (is_statzone(self.sensors[ZONE]))

    @property
    def wasnotin_statzone(self):
        return (is_statzone(self.sensors[ZONE]) is False)

    @property
    def is_statzone_timer_reached(self):
        ''' Return True if the timer has expired, False if not expired or not using Stat Zone '''
        return (self.is_statzone_timer_set and Gb.this_update_secs >= self.statzone_timer)

    @property
    def is_statzone_move_limit_exceeded(self):
        return (self.statzone_dist_moved_km > Gb.statzone_dist_move_limit_km)

    @property
    def is_statzone_timer_set(self):
        return self.statzone_timer > 0

    @property
    def in_statzone_interval_secs(self):
        if self.FromZone_Home.calc_dist_km < 180 or self.is_mobapp_monitored is False:
            return self.statzone_inzone_interval_secs
        return Gb.max_interval_secs / 2

    @property
    def statzone_timer_left(self):
        ''' Return the seconds left before the phone should be moved into a Stationary Zone '''
        if self.is_statzone_timer_set:
            return (self.statzone_timer - time_now_secs())
        else:
            return HIGH_INTEGER

    def statzone_reset_timer(self):
        ''' Set the Stationary Zone timer expiration time '''
        self.statzone_dist_moved_km = 0.0
        self.statzone_timer     = Gb.this_update_secs + Gb.statzone_still_time_secs
        self.statzone_latitude  = self.loc_data_latitude
        self.statzone_longitude = self.loc_data_longitude

    def statzone_clear_timer(self):
        ''' Clear the Stationary Zone timer '''
        self.statzone_reset_timer()
        self.statzone_timer = 0

#--------------------------------------------------------------------
    def update_distance_moved(self, distance):
        self.statzone_dist_moved_km = self.distance_km(self.statzone_latitude, self.statzone_longitude)

        return self.statzone_dist_moved_km

#--------------------------------------------------------------------
    def pause_tracking(self):
        ''' Pause tracking the device '''
        try:
            self.tracking_status = TRACKING_PAUSED
            self.set_button_prefix_icon(RED_STOP)

            msg = RED_ALERT
            if Gb.internet_error: msg += 'OFFLINE'
            else:                 msg += PAUSED

            self.write_ha_sensor_state(NEXT_UPDATE, msg)

            self.display_info_msg()

        except Exception as err:
            log_exception(err)
            pass

#--------------------------------------------------------------------
    @property
    def is_tracking_paused(self):
        '''
        Return:
            True    Device is paused
            False   Device not pause
        '''
        return (self.tracking_status == TRACKING_PAUSED)

#--------------------------------------------------------------------
    def resume_tracking(self, interval_secs=0):
        ''' Resume tracking '''
        try:
            self.write_ha_sensor_state(NEXT_UPDATE, RESUMING)

            self.tracking_status             = TRACKING_RESUMED
            self.set_button_prefix_icon('')
            Gb.is_all_tracking_paused        = False
            Gb.any_device_was_updated_reason = ''
            self.display_info_msg()

            Gb.iCloud3.initialize_5_sec_loop_control_flags()

            if Gb.use_data_source_ICLOUD is False or self.is_data_source_ICLOUD is False:
                self.write_ha_sensor_state(NEXT_UPDATE, '___')
                return

            self.reset_tracking_fields(interval_secs)

        except Exception as err:
            log_exception(err)

#--------------------------------------------------------------------
    def reset_tracking_fields(self, interval_secs=0, max_error_cnt_reached=False):
        '''
        Reset all tracking fields

        Parameters:
            interval_secs - Next Update interval value
        '''
        for FromZone in self.FromZones_by_zone.values():
            # FromZone.next_update_secs = interval_secs
            FromZone.next_update_secs = Gb.this_update_secs + interval_secs
            FromZone.next_update_time = HHMMSS_ZERO if interval_secs == 0 \
                                                    else secs_to_time(Gb.this_update_secs + interval_secs)

        self.FromZone_NextToUpdate        = self.FromZone_Home
        self.next_update_secs             = self.FromZone_Home.next_update_secs
        self.next_update_time             = self.FromZone_Home.next_update_time
        self.is_force_icloud_update     = True

        self.old_loc_cnt                  = 0
        if max_error_cnt_reached is False:
            self.max_error_cycle_cnt      = 0
        self.old_loc_msg                  = ''
        self.is_gps_accuracy_poor                = False
        self.is_outside_zone_no_exit_trigger = False
        self.dev_data_device_status       = "Online"
        self.dev_data_device_status_code  = 200
        self.icloud_update_reason         = 'Trigger > Resume/Relocate'
        self.icloud_no_update_reason      = ''

        self.mobapp_request_loc_first_secs = 0
        self.mobapp_request_loc_last_secs  = 0
        self.passthru_zone_timer           = 0

#--------------------------------------------------------------------
    @property
    def is_tracking_resumed(self):
        '''
        Return
            True    Device is resuming tracking
            False   Device tracking is normal
        '''
        try:
            return (self.tracking_status == TRACKING_RESUMED)

        except Exception as err:
            log_exception(err)
            return False

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   PASSTHRU (ENTER ZONE) DELAY FUNCTIONS
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    @property
    def is_passthru_timer_set(self):
        return (self.passthru_zone_timer > 0)

    @property
    def is_passthru_zone_delay_active(self):
        '''
        See if the device has just entered a non-tracked zone. If it is and
        it's timer has expired, reset the timer

        Return:
            True - Device is still waiting to see if it is ina zone
            False - It is not or the timerhas expired
        '''
        # Not used, not Active
        if Gb.is_passthru_zone_used is False or self.is_passthru_timer_set is False:
            return False

        # Active and has not expired
        if Gb.this_update_secs < self.passthru_zone_timer:
            return True

        # Expired
        self.passthru_zone_timer = 0

        return False

#--------------------------------------------------------------------
    def set_passthru_zone_delay(self, data_source, zone_entered=None, zone_entered_secs=0):
        '''
        The Mobile App may have entered a non-tracked zone. If so, it might be just passing thru the zone and
        not staying in it. Check the passthru_zone_timer to see if the 1-min enter zone delay is still
        in effect or if has expired.

        Return:
            True - Set up passthru delay or it is already set up
            False - Zone was reset and should proceed with an update
        '''
        # Passthru zone is not used or already set up
        passthru_not_used_reason = ''
        if (zone_entered == self.passthru_zone
                or zone_entered == self.loc_data_zone):
            return True

        # Entering a zone not subject to a delay
        if zone_entered in self.FromZones_by_zone:
            passthru_not_used_reason = 'TrackedFrom Zone'
        elif is_statzone(zone_entered):
            passthru_not_used_reason = 'Stat Zone'
        elif zone_entered is None:
            passthru_not_used_reason = 'Unknown Zone'
        elif (data_source == ICLOUD and self.is_location_old_or_gps_poor):
            passthru_not_used_reason = 'Old Location'

        # Not set and next update not reached, set it below
        elif (self.is_passthru_timer_set is False
                and self.is_next_update_time_reached is False):
            pass

        # Time for an update, reset it
        elif self.is_next_update_time_reached:
            self.reset_passthru_zone_delay()
            passthru_not_used_reason = 'Next Update Time Reached'

        # Passthru expire is set, if before enter zone time or this update time, reset it
        elif (self.is_passthru_timer_set
                and (zone_entered_secs > self.passthru_zone_timer
                        or Gb.this_update_secs >= self.passthru_zone_timer)):
            self.reset_passthru_zone_delay()
            passthru_not_used_reason = 'Timer Expired'

        if passthru_not_used_reason:
            post_event(self.devicename,
                        f"Zone Enter Not Delayed > {passthru_not_used_reason}")
            return False

        # Activate Passthru zone
        det_interval.update_all_device_fm_zone_sensors_interval(self, Gb.passthru_zone_interval_secs)

        self.passthru_zone_timer = Gb.this_update_secs + Gb.passthru_zone_interval_secs
        self.passthru_zone = zone_entered

        post_event(self.devicename,
                    f"Enter Zone Delayed > {zone_dname(self.passthru_zone)}, "
                    f"DelayFor-{format_timer(Gb.passthru_zone_interval_secs)}")

        return True

#--------------------------------------------------------------------
    def reset_passthru_zone_delay(self):

        if Gb.is_passthru_zone_used is False or self.is_passthru_timer_set is False:
            return

        # event_msg =(f"Enter Zone Delay Ended > {zone_dname(self.passthru_zone)}")
        # post_event(self.devicename, event_msg)

        self.passthru_zone_timer = 0
        self.passthru_zone = ''

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   NEXT UPDATE TIME AND DISTANCE FUNCTIONS
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    @property
    def is_next_update_time_reached(self):
        '''
        Check to see if any of this Device's DeviceFmZone items will
        need to be updated within the next 5-secs

        Return:
            True    Next update time reached
            False   Next update time not reached
        '''

        if self.FromZone_NextToUpdate is None:
            self.FromZone_LastIn       = self.FromZone_Home
            self.FromZone_BeingUpdated = self.FromZone_Home
            self.FromZone_NextToUpdate = self.FromZone_Home
            self.FromZone_TrackFrom    = self.FromZone_Home
            self.TrackFromBaseZone     = self.FromZone_Home

        if self.was_icloud_initial_locate_done is False:    # or self.is_tracking_resumed:
            return True

        return Gb.this_update_secs >= self.FromZone_NextToUpdate.next_update_secs

#
#--------------------------------------------------------------------
    def _set_next_FromZone_to_update(self):
        '''
        Cycle thru the DeviceFmZones and get the lowest (next) updated secs

        Return:
            next_update_secs for the DeviceFmZone that will be updaed next
        Sets:
            FromZone_NextToUpdate to the object
        '''
        if self.only_track_from_home:
            return self.next_update_secs

        self.next_update_secs = HIGH_INTEGER
        self.FromZone_NextToUpdate = None
        for FromZone in self.FromZones_by_zone.values():
            if FromZone.next_update_secs <= self.next_update_secs:
                self.next_update_secs = FromZone.next_update_secs
                self.FromZone_NextToUpdate = FromZone

        if self.FromZone_NextToUpdate is None:
            self.FromZone_NextToUpdate = self.FromZone_Home
            self.next_update_secs = self.FromZone_Home.next_update_secs

        return self.next_update_secs

#--------------------------------------------------------------------
    def calculate_distance_moved(self):
        '''
        Calculate the distance (km) from the last updated location to
        the current location
        '''
        if self.sensor_zone == NOT_SET:
            self.loc_data_dist_moved_km = 0.00001
        else:
            self.loc_data_dist_moved_km = gps_distance_km(self.sensors[GPS], self.loc_data_gps)
        self.loc_data_time_moved_from = self.sensors[LAST_LOCATED_DATETIME]
        self.loc_data_time_moved_to   = self.loc_data_datetime

#--------------------------------------------------------------------
    def distance_m(self, to_latitude, to_longitude):
        to_gps = (to_latitude, to_longitude)
        distance = gps_distance_m(self.loc_data_gps, to_gps)
        distance = 0.0 if distance < .002 else distance
        return distance

    def distance_km(self, to_latitude, to_longitude):
        to_gps = (to_latitude, to_longitude)
        distance = gps_distance_km(self.loc_data_gps, to_gps)
        distance = 0.0 if distance < .00002 else distance
        return distance

    # UNUSED (10/31/2026) - not called anywhere. Commented out, delete after v3.8.0
    # def Distance_m(self, Device_or_Zone):
    #     return self.distance_m(Device_or_Zone.latitude, Device_or_Zone.longitude)

    def Distance_km(self, Device_or_Zone):
        return self.distance_km(Device_or_Zone.latitude, Device_or_Zone.longitude)

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   UPDATE DEVICE_TRACKER AND SENSORS FUNCTIONS
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def write_ha_device_tracker_state(self):
        ''' Update the device_tracker entity for this device '''
        if self.DeviceTracker:
            self.DeviceTracker.write_ha_device_tracker_state()

        self._update_restore_state_values()

#--------------------------------------------------------------------
    def write_ha_sensor_state(self, sensor_name, sensor_value):
        '''
        Display a value in a ic3 sensor field

        Input:
            sensor_name     Attribute field name (LOCATED_DATETIME)
            sensor_value    Value that should be displayed (self.loc_data_datetime)
        '''
        if instr(sensor_name, BATTERY) and self.sensors[BATTERY] < 1:
            return

        self.sensors[sensor_name] = sensor_value

        self.write_ha_sensors_state([sensor_name])

#--------------------------------------------------------------------
    def write_ha_sensors_state(self, sensors=None):
        ''' Update the sensors for the Device that are in the sensor_list '''

        try:
            if sensors:
                update_sensors_list = {k:v  for sensor in sensors
                                            for k, v in self.Sensors.items()
                                            if k == sensor}
            else:
                update_sensors_list = self.Sensors.copy()

            update_sensors_list = self._update_battery_sensors(update_sensors_list)

            if is_empty(update_sensors_list):
                return

            for sensor, Sensor in update_sensors_list.items():
                Sensor.write_ha_sensor_state()

            self._update_restore_state_values()

        except Exception as err:
            log_exception(err)

#--------------------------------------------------------------------
    def write_ha_device_from_zone_sensors_state(self, sensors=None):
        ''' Update the sensors for the Device that are in the sensor_list '''

        if sensors:
            update_sensors_list = {k:v  for sensor in sensors
                                        for k, v in self.Sensors_from_zone.items()
                                        if k.startswith(sensor)}
        else:
            update_sensors_list = self.Sensors_from_zone

        for sensor, Sensor in update_sensors_list.items():
            Sensor.write_ha_sensor_state()

        # rc9 Added update restore state
        self._update_restore_state_values()

#--------------------------------------------------------------------
    def _update_restore_state_values(self):
        """ Save the Device's updated sensors in the icloud3.restore_state file """

        if (self.can_update_sensors is False
                or is_running_in_event_loop()):
            return

        Gb.restore_state_devices[self.devicename] = {}
        Gb.restore_state_devices[self.devicename]['last_update'] = datetime_now()
        Gb.restore_state_devices[self.devicename]['sensors']     = copy.deepcopy(self.sensors)
        Gb.restore_state_devices[self.devicename]['mobapp']      = self._restore_state_save_mobapp_items()
        Gb.restore_state_devices[self.devicename]['other']       = self._restore_state_save_other_items()

        Gb.restore_state_devices[self.devicename]['from_zone'] = {}
        for from_zone, FromZone in self.FromZones_by_zone.items():
            Gb.restore_state_devices[self.devicename]['from_zone'][from_zone] = copy.deepcopy(FromZone.sensors)

        restore_state.write_icloud3_restore_state_file()

#--------------------------------------------------------------------
    def _restore_state_save_mobapp_items(self):
        '''
        Build dictionary of Mobile App items to be saved in restore_state file
        '''
        mobapp_items = {}
        mobapp_items['state']          = self.mobapp_data_state
        mobapp_items['latitude']       = self.mobapp_data_latitude
        mobapp_items['longitude']      = self.mobapp_data_longitude
        mobapp_items['source_type']    = self.mobapp_data_source_type
        mobapp_items['state_secs']     = self.mobapp_data_state_secs
        mobapp_items['state_time']     = self.mobapp_data_state_time
        mobapp_items['trigger_secs']   = self.mobapp_data_trigger_secs
        mobapp_items['trigger_time']   = self.mobapp_data_trigger_time
        mobapp_items['secs']           = self.mobapp_data_secs
        mobapp_items['time']           = self.mobapp_data_time
        mobapp_items['trigger']        = self.mobapp_data_trigger

        mobapp_items['battery_level']    = self.mobapp_battery_level
        mobapp_items['battery_charging'] = self.mobapp_battery_charging
        mobapp_items['battery_status']   = self.mobapp_battery_status
        mobapp_items['battery_update_secs'] = self.mobapp_battery_update_secs
        return mobapp_items


#--------------------------------------------------------------------
    def _restore_state_reset_mobapp_items(self):

        try:
            mobapp_items = Gb.restore_state_devices[self.devicename]['mobapp']

            self.mobapp_data_state          = mobapp_items['state']
            self.mobapp_data_latitude       = mobapp_items['latitude']
            self.mobapp_data_longitude      = mobapp_items['longitude']
            self.mobapp_data_source_type    = mobapp_items['source_type']
            self.mobapp_data_state_secs     = mobapp_items['state_secs']
            self.mobapp_data_state_time     = mobapp_items['state_time']
            self.mobapp_data_trigger_secs   = mobapp_items['trigger_secs']
            self.mobapp_data_trigger_time   = mobapp_items['trigger_time']
            self.mobapp_data_secs           = mobapp_items['secs']
            self.mobapp_data_time           = mobapp_items['time']
            self.mobapp_data_trigger        = mobapp_items['trigger']

            self.mobapp_battery_level       = mobapp_items['battery_level']
            self.mobapp_battery_charging = mobapp_items['battery_charging']
            self.mobapp_battery_status      = mobapp_items['battery_status']
            self.mobapp_battery_update_secs =  mobapp_items['battery_update_secs']

        except Exception as err:
            #log_exception(err)
            pass

#--------------------------------------------------------------------
    def _restore_state_save_other_items(self):
        '''
        Build dictionary of Otheritems to be saved in restore_state file
        '''
        other_items = {
            'zone': self.loc_data_zone,
            'zone_change_secs': self.zone_change_secs,
            'zone_change_datetime': self.zone_change_datetime
        }

        return other_items

#--------------------------------------------------------------------
    def restore_state_reset_other_items(self):

        try:

            device_items = Gb.restore_state_devices[self.devicename]
            if 'other' in device_items:
                other_items = device_items['other']
                if other_items.get('zone', '') == self.loc_data_zone:
                    self.zone_change_secs     = other_items['zone_change_secs']
                    self.zone_change_datetime = other_items['zone_change_datetime']

            self.zone_enter_secs = self.sensors[ZONE_ENTER_SECS]
            self.zone_exit_secs  = self.sensors[ZONE_EXIT_SECS]
            self.last_zone       = self.sensors[LAST_ZONE_NAME]
            self.dev_data_battery_level  = self.sensors[BATTERY]
            self.dev_data_battery_status = self.sensors[BATTERY_STATUS]
            self.dev_data_battery_source = self.sensors[BATTERY_SOURCE]

            self.sensors[DISTANCE_TO_OTHER_DEVICES] = {}
            self.sensors[DISTANCE_TO_OTHER_DEVICES_DATETIME] = HHMMSS_ZERO
            self.sensors[ALERT] = ''

        except Exception as err:
            log_exception(err)
            pass

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   UPDATE SENSORS FUNCTIONS
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    @property
    def badge_sensor_value(self):
        """ Determine the badge sensor state value """

        try:
            # Tracking Paused
            if self.is_tracking_paused:
                sensor_value = PAUSED_CAPS

            # Display zone name if in a zone
            elif self.isin_zone and self.isnotin_statzone:
                sensor_value = self.loc_data_zone_fname

            # Display the distance to Home
            elif self.FromZone_Home:
                sensor_value = (km_to_um(self.FromZone_Home.zone_dist_km))

            else:
                sensor_value = BLANK_SENSOR_FIELD

        except Exception as err:
            log_exception(err)
            sensor_value = BLANK_SENSOR_FIELD

        return sensor_value
#--------------------------------------------------------------------
    def _update_battery_sensors(self, update_sensors_list):

        if BATTERY not in update_sensors_list:
            return update_sensors_list

        if (self.dev_data_battery_level < 1
                or (self.dev_data_battery_level == self.sensors[BATTERY]
                    and self.format_battery_status == self.sensors[BATTERY_STATUS])
                    and Gb.is_icloud3_startup_inprocess is False):
            update_sensors_list.pop(BATTERY, None)
            update_sensors_list.pop(BATTERY_STATUS, None)
            update_sensors_list.pop(BATTERY_SOURCE, None)
            return update_sensors_list

        self._set_battery_sensor_values()

        return update_sensors_list

    def _set_battery_sensor_values(self):
        self.sensors[BATTERY]          = self.dev_data_battery_level
        self.sensors[BATTERY_STATUS]   = self.format_battery_status
        self.sensors[BATTERY_SOURCE]   = self.dev_data_battery_source
        self.sensors[BATTERY_UPDATE_TIME] = self.format_battery_time
        self.sensors[BATTERY_ICLOUD]   = self.battery_info[ICLOUD]
        self.sensors[BATTERY_MOBAPP]   = self.battery_info[MOBAPP]
        if self.dev_data_battery_source == ICLOUD:
            self.sensors[BATTERY_LATEST] = f"(iCloud) {self.sensors[BATTERY_ICLOUD]}"
            self.sensors[BATTERY_ICLOUD] = f"(Latest) {self.sensors[BATTERY_ICLOUD]}"
        elif self.dev_data_battery_source == MOBAPP:
            self.sensors[BATTERY_LATEST] = f"(MobApp) {self.sensors[BATTERY_MOBAPP]}"
            self.sensors[BATTERY_MOBAPP] = f"(Latest) {self.sensors[BATTERY_MOBAPP]}"


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   CALCULATE THE OLD LOCATION THRESHOLD FOR THE DEVICE
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def calculate_old_location_threshold(self):
        """
        The old_loc_threshold_secs is used to determine if the Device's location is too
        old to be used. If it is too old, the Device's location will be requested again
        using an interval calculated in the determine_interval_after_error routine. The
        old_loc_threshold_secs is recalculated each time the Device's location is
        updated.
        """
        try:
            # Device is approaching a TrackFmZone (distance less than 1-km, on a 15-secs
            # interval). Set threshold to 15-secs so the location will be updated
            # immediately. Only use small interval if already retries 4 times (rc9)
            if (self.is_approaching_tracked_zone
                    and self.old_loc_cnt <= 4):
                self.old_loc_threshold_secs = 30 + Gb.old_location_adjustment
                return

            # Get smallest interval of all zones being tracked from
            interval_secs = HIGH_INTEGER
            for from_zone, FromZone in self.FromZones_by_zone.items():
                if FromZone.interval_secs < interval_secs:
                    interval_secs = FromZone.interval_secs

            threshold_secs = 60
            if self.isin_zone:
                threshold_secs = interval_secs * .025        # 2.5% of interval_secs time
                if threshold_secs < 120: threshold_secs = 120

            elif self.FromZone_BeingUpdated.zone_dist_km > 5:
                threshold_secs = 180

            elif interval_secs < 90:
                threshold_secs = 60
            else:
                threshold_secs = interval_secs * .125

            if self.is_passthru_timer_set:
                threshold_secs = 15
            elif threshold_secs < 60:
                threshold_secs = 60
            elif threshold_secs > 600:
                threshold_secs = 600

            if (Gb.old_location_threshold > 0
                    and threshold_secs > Gb.old_location_threshold):
                threshold_secs = Gb.old_location_threshold

            self.old_loc_threshold_secs = threshold_secs + Gb.old_location_adjustment

        except Exception as err:
            log_exception(err)
            post_internal_error('Calc Old Threshold', traceback.format_exc)
            self.old_loc_threshold_secs = 120

#--------------------------------------------------------------------
    def is_location_data_rejected(self):
        '''
        Post an event message describing the location/gps status of the data being used
        '''
        if (self.is_location_gps_good
                or self.is_dev_data_source_NOT_SET
                or self.loc_data_secs > self.last_update_loc_secs
                or self.is_offline is False):
            return False

        try:
            interval, error_cnt, max_error_cnt = det_interval.get_error_retry_interval(self)
            det_interval.update_all_device_fm_zone_sensors_interval(self, interval)

            if self.old_loc_cnt < 2:
                return False

            reason_msg = ''

            if self.is_tracked:
                if self.loc_data_isold:
                    reason_msg = (f"Old>{format_timer(self.old_loc_threshold_secs)}")
                elif self.loc_data_ispoorgps:
                    reason_msg = (f"PoorGPS>{Gb.gps_accuracy_threshold}m")

            post_event(self.devicename,
                        f"Rejected #{self.old_loc_cnt} > "
                        f"{self.dev_data_source}-{self.loc_data_time_gps}, "
                        f"{format_age(self.loc_data_secs)}, "
                        f"{reason_msg}, "
                        f"NextUpdate-{secs_to_time(self.next_update_secs)} "
                        f"({format_timer(interval)}), "
                        f"LastUpdate-{format_age(self.last_update_loc_secs)}")

        except Exception as err:
            log_exception(err)

        return True

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   UPDATE DISTANCE TO OTHER DEVICES
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>

    # Used in sensor._format_devices_distance_extra_attrs to build device dust sttrs
    def other_device_distance(self, other_devicename):
        return self.dist_to_other_devices[other_devicename][0]

    def update_distance_to_other_devices(self):
        '''
        Cycle through all devices and update this device's and the other device's
        dist_to_other_device_info field

        This is run when the self device's location is updated.

        {devicename: [distance_m, gps_accuracy_factor, loc_time (newer), display_text]}
        '''
        update_at_time = secs_to_hhmm(self.loc_data_secs)
        self.dist_to_other_devices_secs = self.loc_data_secs

        for _devicename, _Device in Gb.Devices_by_devicename.items():
            if _Device is self:
                continue

            dist_apart_m     = _Device.distance_m(self.loc_data_latitude, self.loc_data_longitude)
            min_gps_accuracy = (min(self.loc_data_gps_accuracy, _Device.loc_data_gps_accuracy))
            gps_msg          = f"±{min_gps_accuracy}" if min_gps_accuracy > Gb.gps_accuracy_threshold else ''
            loc_data_time    = secs_to_hhmm(_Device.loc_data_secs)
            time_msg         = f" ({loc_data_time})"
            display_text     = f"{m_to_um(dist_apart_m)}{gps_msg}{time_msg}"
            dist_apart_data = [dist_apart_m, min_gps_accuracy, _Device.loc_data_secs, display_text]

            time_msg2        = f" (^SECS={_Device.loc_data_secs}^)"
            display_text2    = f"{m_to_um(dist_apart_m)}{gps_msg}{time_msg2}"
            dist_apart_data2 = [dist_apart_m, min_gps_accuracy, _Device.loc_data_secs, display_text2]

            try:
                self.dist_to_other_devices[_devicename] = dist_apart_data
                _Device.dist_to_other_devices[self.devicename] = dist_apart_data

                self.dist_to_other_devices2[_devicename] = \
                _Device.dist_to_other_devices2[self.devicename] = dist_apart_data2

                Gb.dist_to_other_devices_update_sensor_list.add(self.devicename)
                Gb.dist_to_other_devices_update_sensor_list.add(_devicename)

            except Exception as err:
                log_exception(err)

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   UPDATE BATTERY INFORMATION
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def update_battery_data_from_mobapp(self):
        '''
        Update the battery info from the Mobile App if the Mobile App data is newer than the iCloud
        battery info. Then update the sensors if it has changed.

        sensor.gary_iphone_app_battery_level entity_attrs={'unit_of_measurement': '%', 'device_class':
            'battery', 'icon': 'mdi:battery-charging-80', 'friendly_name': 'Gary-iPhone-app Battery Level',
            'state': '82', 'last_changed_secs': 1680080444, 'last_changed_time': '5:00:44a'},
        battery_level_attrs={'unit_of_measurement': '%',
            'device_class': 'battery', 'icon': 'mdi:battery-60',
            'friendly_name': 'Gary-iPhone-app Battery Level',
            'last_changed_secs': 1784531678, 'last_changed_time': '3:14:38a',
            'last_updated_secs': 1784531678, 'last_updated_time': '3:14:38a',
            'last_reported_secs': 1784531678, 'last_reported_time': '3:14:38a', 'state': '65'}   |
        sensor.gary_iphone_app_battery_state entity_attrs={'Low Power Mode': False,
            'icon': 'mdi:battery-charging-80', 'friendly_name': 'Gary-iPhone-app Battery State',
            'state': 'charging', 'last_changed_secs': 1680080444, 'last_changed_time': '5:00:44a'}

        Return:
            True - Data has changed
            False - Data has not changed
        '''
        if (self.is_mobapp_monitored is False
                or Gb.conf_data_source_MOBAPP is False
                or self.mobapp.get(BATTERY_LEVEL) is None
                or self.is_dev_data_source_NOT_SET
                or Gb.is_icloud3_startup_inprocess):
            return False

        try:
            battery_level_attrs = entity_io.get_mobapp_battery_attrs(self.mobapp[BATTERY_LEVEL],
                                                    battery_state_entity_id=self.mobapp.get(BATTERY_STATUS))

            try:
                if (battery_level_attrs[STATE] == self.mobapp_battery_level
                        and battery_level_attrs[BATTERY_CHARGING] == self.mobapp_battery_charging):
                    return False

            except Exception as err:
                return False

            self.mobapp_battery_level       = battery_level_attrs[STATE]
            self.mobapp_battery_charging    = battery_level_attrs[BATTERY_CHARGING]
            self.mobapp_battery_status      = battery_level_attrs[BATTERY_STATUS]
            # Plugging in/unplugging changes the battery_state sensor, not the level sensor
            self.mobapp_battery_update_secs = max(battery_level_attrs[LAST_UPDATED_SECS],
                                                        battery_level_attrs[LAST_CHANGED_SECS],
                                                        entity_io.get_last_changed_time(
                                                                self.mobapp.get(BATTERY_STATUS, '')))

        except Exception as err:
            # log_exception(err)
            return False

        log_debug_msg(f"MOBAPP {self.devicename} > MobApp Battery > "
            f"{self.mobapp_battery_level}, "
            f"Updated-{secs_to_time(self.mobapp_battery_update_secs)}, "
            f"{self.mobapp_battery_status}")

        self._update_battery_data_and_sensors(MOBAPP)

        return True

#-------------------------------------------------------------------
    def _update_battery_data_and_sensors(self, source):
        '''
        Update the dev_data_battery and mobapp_battery fields with the battery data if this
        data is newer

        With the MobApp, Apple reports battery level with 5% adjustment resulting in an
        incorrect value. Values of 78%-82% report 80%. If so, override with the last value if
        the last value is +-2 of the current MobApp value.
        '''

        # The newest data source sets the charging status. The level is only changed by the
        # MobApp if it is more than 3% from the current level so the exact iCloud level and
        # the rounded MobApp level (98% reported as 100%) do not keep replacing each other.
        level_source = charging_source = ''
        if self.icloud_battery_update_secs > self.mobapp_battery_update_secs:
            charging_source = ICLOUD
            if self.icloud_battery_update_secs > self.dev_data_battery_update_secs:
                level_source = ICLOUD

        elif self.mobapp_battery_update_secs > self.icloud_battery_update_secs:
            charging_source = MOBAPP
            battery_from = self.mobapp_battery_level - 3
            battery_to   = self.mobapp_battery_level + 3
            if (self.mobapp_battery_update_secs > self.dev_data_battery_update_secs
                    and is_between(self.dev_data_battery_level, battery_from, battery_to) is False):
                level_source = MOBAPP

        if level_source == ICLOUD:
            self.dev_data_battery_source      = ICLOUD
            self.dev_data_battery_level       = self.icloud_battery_level
            self.dev_data_battery_update_secs = self.icloud_battery_update_secs

        elif level_source == MOBAPP:
            self.dev_data_battery_source      = MOBAPP
            self.dev_data_battery_level       = self.mobapp_battery_level
            self.dev_data_battery_update_secs = self.mobapp_battery_update_secs

        if charging_source == ICLOUD:
            self.dev_data_battery_charging_source = ICLOUD
            self.dev_data_battery_charging    = self.icloud_battery_charging
            self.dev_data_battery_status      = self.icloud_battery_status

        elif charging_source == MOBAPP:
            self.dev_data_battery_charging_source = MOBAPP
            self.dev_data_battery_charging    = self.mobapp_battery_charging
            self.dev_data_battery_status      = self.mobapp_battery_status

        if level_source or charging_source:
            self.write_ha_sensors_state([BATTERY, BATTERY_STATUS, BADGE])
            self.display_battery_info_msg(force_display=True)

#-------------------------------------------------------------------
    def display_battery_info_msg(self, force_display=False):
        '''
        Display the Battery info msg if the status (Charging, Not Charging) has changed or the
        battery level is divisible by 5 (80, 85, etc.)
        '''

        if self.dev_data_battery_update_secs == 0:
            return False

        mobapp_msg = f" ({PLUS_MINUS}2%)" if self.dev_data_battery_source == MOBAPP else ''
        battery_msg = f"{self.dev_data_battery_level}%{mobapp_msg}, {self.format_battery_status}"


        loc_msg = ''
        # if self.isin_zone and self.isnotin_statzone:
        #     loc_msg = f"{self.loc_data_zone_fname}, "
        # elif self.is_monitored:
        #     loc_msg = f"{self.loc_data_zone_fname}, "
        # elif self.FromZone_Home and self.FromZone_Home.zone_dist_km > 0:
        #     loc_msg = f"Home-{(km_to_um(self.FromZone_Home.zone_dist_km))}, "
        # else:
        #     loc_msg = ''

        if battery_msg == self.last_battery_msg:
            return

        post_event(self.devicename,
                f"{loc_msg}"
                f"Battery > {battery_msg} ({self.dev_data_battery_source}), "
                f"Updated {secs_to_hhmm(self.dev_data_battery_update_secs)}")

        if Gb.EvLog.evlog_attrs['selected_dname'] == self.devicename:
            Gb.EvLog.update_event_log_display(self.devicename)

        self.last_battery_msg_time        = secs_to_hhmm(self.dev_data_battery_update_secs)
        self.last_battery_msg             = battery_msg
        self.last_battery_msg_secs        = time_now_secs()

        return True


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   Update the Device data from the Mobile App raw data or from the AADev
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def update_dev_loc_data_from_raw_data_MOBAPP(self, AADev=None):
        if (self.loc_data_secs >= self.mobapp_data_secs
                or self.mobapp_data_secs == 0):
            return

        self.last_data_update_secs = time_now_secs()

        self.dev_data_source            = MOBAPP
        self.dev_data_fname             = self.fname
        self.dev_data_device_class      = self.device_type
        self.dev_data_device_status     = "Online"
        self.dev_data_device_status_code = 200

        self._update_battery_data_and_sensors(MOBAPP)

        self.loc_data_latitude          = self.mobapp_data_latitude
        self.loc_data_longitude         = self.mobapp_data_longitude
        self.loc_data_position_type     = self.mobapp_data_source_type
        self.loc_data_gps_accuracy      = self.mobapp_data_gps_accuracy
        self.loc_data_vert_accuracy     = self.mobapp_data_vertical_accuracy
        self.loc_data_altitude          = self.mobapp_data_altitude
        self.loc_data_secs              = self.mobapp_data_secs
        self.loc_data_time              = secs_to_time(self.mobapp_data_secs)
        self.loc_data_datetime          = secs_to_datetime(self.mobapp_data_secs)

        # rc3 Check old location when data is set
        if self.is_location_gps_good: self.old_loc_cnt = 0
        self.calculate_distance_moved()
        self.update_distance_to_other_devices()
        self.write_ha_sensors_state([LAST_LOCATED, NEXT_UPDATE, LAST_UPDATE])

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def update_dev_loc_data_from_raw_data_ICLOUD(self, AADev, requesting_device_flag=True):
        '''
        Update the Device's location data with the AADev (iCloud) from the iCloud Account.

        Parameters:
            AADev - iCloud object to be used to update this Device
            requesting_device_flag - Multiple devices can be updated since all device info is returned
                    from iCloud on a location request.
                        True-   This is the Device that requested the update and the Update Location
                                info should be displayed in the Event Log
                        False - This is another device and do not display the Update Location msg
        '''

        if (AADev is None
                or AADev.device_data is None
                or LOCATION not in AADev.device_data
                or AADev.device_data[LOCATION] is None
                or (AADev.location_secs <= self.loc_data_secs and self.loc_data_secs > 0)):
            return

        self.last_data_update_secs = time_now_secs()

        location                      = AADev.device_data[LOCATION]
        location_secs                 = AADev.location_secs
        AADev.last_used_location_secs = AADev.location_secs
        AADev.last_used_location_time = AADev.location_time

        self.dev_data_source          = AADev.data_source
        self.dev_data_fname           = AADev.device_data.get(NAME, "")
        self.dev_data_device_class    = AADev.device_data.get(ICLOUD_DEVICE_CLASS, "")
        self.dev_data_low_power_mode  = AADev.device_data.get(ICLOUD_LOW_POWER_MODE, "")

        if AADev.device_data.get(ICLOUD_BATTERY_LEVEL):
            self.icloud_battery_level       = AADev.battery_level
            self.icloud_battery_charging    = self._get_icloud_charging_state(AADev)
            self.icloud_battery_status      = BATTERY_CHARGING_DESC[self.icloud_battery_charging]
            self.icloud_battery_update_secs = location_secs

        self._update_battery_data_and_sensors(ICLOUD)

        self.dev_data_device_status_code = AADev.device_data.get(ICLOUD_DEVICE_STATUS, 0)
        self.dev_data_device_status      = DEVICE_STATUS_CODES.get(self.dev_data_device_status_code, UNKNOWN)

        self.loc_data_latitude       = location.get(LATITUDE, 0)
        self.loc_data_longitude      = location.get(LONGITUDE, 0)
        self.loc_data_position_type  = location.get(ICLOUD_POSITION_TYPE, '')
        self.loc_data_gps_accuracy   = round(location.get(ICLOUD_HORIZONTAL_ACCURACY, 0))
        self.loc_data_secs           = location_secs
        self.loc_data_time           = secs_to_time(location_secs)
        self.loc_data_datetime       = secs_to_datetime(location_secs)
        self.loc_data_altitude       = float(f"{location.get(ALTITUDE, 0):.1f}")
        self.loc_data_vert_accuracy  = round(location.get(ICLOUD_VERTICAL_ACCURACY, 0))
        self.loc_data_isold          = location.get('isOld', False)
        self.loc_data_ispoorgps      = location.get('isInaccurate', False)

        if self.loc_data_position_type == 'Wifi': self.loc_data_position_type = 'WiFi'
        if self.is_location_gps_good: self.old_loc_cnt = 0
        self.calculate_distance_moved()
        self.update_distance_to_other_devices()
        self.write_ha_sensors_state([LAST_LOCATED, NEXT_UPDATE, LAST_UPDATE])

#-------------------------------------------------------------------
    def _get_icloud_charging_state(self, AADev):
        '''
        BATTERY_CHARGING_DESC = ['Unknown', 'NotCharging', 'Low', 'Charging', 'Charged']
        '''

        if AADev.battery_level > 99:
            charging_state = CHARGING_CHARGED
        elif AADev.battery_status == 'Charging':
            charging_state = CHARGING_CHARGING
        elif AADev.battery_level > 0 and AADev.battery_level < BATTERY_LEVEL_LOW:
            charging_state = CHARGING_LOW
        else:
            charging_state = CHARGING_NOTCHARGING

        return charging_state

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def update_sensor_values_from_data_fields(self):
        #Note: Final prep and update device attributes via
        #device_tracker.see. The gps location, battery, and
        #gps accuracy are not part of the attrs variable and are
        #reformatted into device attributes by 'See'. The gps
        #location goes to 'See' as a "(latitude, longitude)" pair.
        #'See' converts them to LATITUDE and LONGITUDE
        #and discards the 'gps' item.

        # Determine the soonest DeviceFmZone to update, then get the sensor
        # values to be displayed with the Device sensors

        try:
            self._set_next_FromZone_to_update()
            det_interval.set_dist_to_devices(post_event_msg=False)
            det_interval.format_dist_to_devices_msg(self, time=True, age=False)

            # Initialize Batttery if not set up. Then Update in _update_battery_sensors
            if self.sensors[BATTERY] < 1 and self.dev_data_battery_level >= 1:
                self._set_battery_sensor_values()


            # Device related sensors
            self.sensors[DEVICE_STATUS]        = self.device_status
            self.sensors[LOW_POWER_MODE]       = self.dev_data_low_power_mode
            self.sensors[BADGE]                = self.badge_sensor_value
            self.sensors[INFO]                 = self.display_info_msg()

            # Location related items
            self.sensors['last_gps']           = self.sensors[GPS]
            self.sensors[GPS]                  = (self.loc_data_latitude, self.loc_data_longitude)
            self.sensors[LATITUDE]             = self.loc_data_latitude
            self.sensors[LONGITUDE]            = self.loc_data_longitude
            self.sensors[GPS_ACCURACY]         = self.loc_data_gps_accuracy
            self.sensors[ALTITUDE]             = self.loc_data_altitude
            self.sensors[VERT_ACCURACY]        = self.loc_data_vert_accuracy
            self.sensors[LOCATION_SOURCE]      = self.dev_data_source
            self.sensors[NEAR_DEVICE_USED]     = self.near_device_used
            self.sensors[TRIGGER]              = self.trigger
            self.sensors[LAST_LOCATED_DATETIME]= self.loc_data_datetime
            self.sensors[LAST_LOCATED_TIME]    = self.loc_data_time
            self.sensors[LAST_LOCATED]         = self.loc_data_time
            self.sensors[LAST_LOCATED_SECS]    = self.loc_data_secs
            self.sensors[DISTANCE_TO_DEVICES]  = det_interval.format_dist_to_devices_msg(self, time=True, age=False)
            self.sensors[MOVED_DISTANCE]       = self.loc_data_dist_moved_km
            self.sensors[MOVED_TIME_FROM]      = self.loc_data_time_moved_from
            self.sensors[MOVED_TIME_TO]        = self.loc_data_time_moved_to
            self.sensors[ZONE_DATETIME]        = secs_to_datetime(self.zone_change_secs)

            if self.FromZone_NextToUpdate is None:
                self.FromZone_NextToUpdate = self.FromZone_Home
            self.interval_secs                 = self.FromZone_NextToUpdate.interval_secs
            self.interval_str                  = self.FromZone_NextToUpdate.interval_str
            self.next_update_secs              = self.FromZone_NextToUpdate.next_update_secs
            self.sensors[INTERVAL]             = self.FromZone_NextToUpdate.sensors[INTERVAL]
            self.sensors[INTERVAL_METHOD]      = self.FromZone_NextToUpdate.sensors[INTERVAL_METHOD]
            self.sensors[NEXT_UPDATE_DATETIME] = self.FromZone_NextToUpdate.sensors[NEXT_UPDATE_DATETIME]
            self.sensors[NEXT_UPDATE_TIME]     = self.FromZone_NextToUpdate.sensors[NEXT_UPDATE_TIME]
            self.sensors[NEXT_UPDATE]          = self.FromZone_NextToUpdate.sensors[NEXT_UPDATE]

            if self.FromZone_TrackFrom is None: self.FromZone_TrackFrom = self.FromZone_Home
            self.sensors[FROM_ZONE]            = self.FromZone_TrackFrom.from_zone
            self.sensors[LAST_UPDATE_DATETIME] = self.FromZone_TrackFrom.sensors[LAST_UPDATE_DATETIME]
            self.sensors[LAST_UPDATE_TIME]     = self.FromZone_TrackFrom.sensors[LAST_UPDATE_TIME]
            self.sensors[LAST_UPDATE]          = self.FromZone_TrackFrom.sensors[LAST_UPDATE]
            self.sensors[TRAVEL_TIME]          = self.FromZone_TrackFrom.sensors[TRAVEL_TIME]
            self.sensors[TRAVEL_TIME_MIN]      = self.FromZone_TrackFrom.sensors[TRAVEL_TIME_MIN]
            self.sensors[TRAVEL_TIME_HHMM]     = self.FromZone_TrackFrom.sensors[TRAVEL_TIME_HHMM]
            self.sensors[ARRIVAL_TIME]         = self.FromZone_TrackFrom.sensors[ARRIVAL_TIME]
            self.sensors[ZONE_DISTANCE]        = self.FromZone_TrackFrom.sensors[ZONE_DISTANCE]
            self.sensors[ZONE_DISTANCE_M]      = self.FromZone_TrackFrom.sensors[ZONE_DISTANCE_M]
            self.sensors[ZONE_DISTANCE_M_EDGE] = self.FromZone_TrackFrom.sensors[ZONE_DISTANCE_M_EDGE]
            self.sensors[MAX_DISTANCE]         = self.FromZone_TrackFrom.sensors[MAX_DISTANCE]
            self.sensors[WENT_3KM]             = 'true' if self.went_3km else 'false'
            self.sensors[WAZE_DISTANCE]        = self.FromZone_TrackFrom.sensors[WAZE_DISTANCE]
            self.sensors[WAZE_METHOD]          = self.FromZone_TrackFrom.sensors[WAZE_METHOD]
            self.sensors[CALC_DISTANCE]        = self.FromZone_TrackFrom.sensors[CALC_DISTANCE]

            self.sensors[HOME_DISTANCE]        = self.FromZone_Home.sensors[ZONE_DISTANCE]
            self.FromZone_TrackFrom.dir_of_travel = dir_of_travel = \
                    self.FromZone_TrackFrom.sensors[DIR_OF_TRAVEL]

            self.sensors[DIR_OF_TRAVEL] = dir_of_travel

            # Update the last zone info if the device was in a zone and now not in a zone or went immediatelly from
            # one zone to another (it was in a zone and still is in a zone and the old zone is differenent than the new zone)
            if (self.wasnotin_statzone
                    and (self.wasin_zone and self.isnotin_zone)
                    or  (self.wasin_zone and self.isin_zone and self.sensors[ZONE] != self.loc_data_zone)):
                self.last_zone                   = self.sensors[ZONE]
                self.sensors[LAST_ZONE]          = self.sensors[ZONE]
                self.sensors[LAST_ZONE_DNAME]    = self.sensors[ZONE_DNAME]
                self.sensors[LAST_ZONE_NAME]     = self.sensors[ZONE_NAME]
                self.sensors[LAST_ZONE_FNAME]    = self.sensors[ZONE_FNAME]
                self.sensors[LAST_ZONE_DATETIME] = secs_to_datetime(time_now_secs())


            if Zone := Gb.Zones_by_zone.get(self.loc_data_zone):
                self.sensors[ZONE] = self.loc_data_zone
            else:
                Zone = Gb.HomeZone
                self.sensors[ZONE] = self.loc_data_zone = HOME

            self.sensors[ZONE_DNAME] = Zone.dname
            self.sensors[ZONE_NAME]  = Zone.name
            self.sensors[ZONE_FNAME] = Zone.fname

            self.sensors[ZONE_ENTER_SECS] = self.zone_enter_secs
            self.sensors[ZONE_EXIT_SECS]  = self.zone_exit_secs

            self.sensors[DEVICE_TRACKER_STATE] = self.format_device_tracker_state(Zone)

            self.last_update_loc_secs = self.loc_data_secs
            self.last_update_loc_time = self.loc_data_time
            self.last_update_gps_accuracy = self.loc_data_gps_accuracy

            self._set_sensors_special_icon()

        except Exception as err:
            post_internal_error('Set Attributes', traceback.format_exc)

#----------------------------------------------------------------------------
    def _set_sensors_special_icon(self):
        '''
        Determine if the sensor icon should be customized for the sensor's value. If so,
        set it.

        The values are:
            - zone sensosr: icons are home or for a generic zone
            - direction-of-travel sensor:  based on towards, away from or inzone
            - next_update sensor: icon when the time is for a track-from-zone
        '''

        self.sensors_icon = {}
        for sensor_name in SENSOR_LIST_ZONE_NAME:
            zone = self.sensors[sensor_name]
            if is_statzone(zone):
                self.sensors_icon[sensor_name] = SENSOR_ICONS[INZONE_STATZONE]
            if zone in [HOME, HOME_FNAME]:
                self.sensors_icon[sensor_name] = SENSOR_ICONS[INZONE_HOME]

        dir_of_travel = self.sensors[DIR_OF_TRAVEL]
        if dir_of_travel == TOWARDS:
            icon = TOWARDS_HOME if self.is_tracking_from_home else TOWARDS
            self.sensors_icon[DIR_OF_TRAVEL] = SENSOR_ICONS[icon]

        elif dir_of_travel == AWAY_FROM:
            icon = AWAY_FROM_HOME if self.is_tracking_from_home else AWAY_FROM
            self.sensors_icon[DIR_OF_TRAVEL] = SENSOR_ICONS[icon]

        elif dir_of_travel in [INZONE, INZONE_STATZONE]:
            if self.loc_data_zone == HOME:
                self.sensors_icon[DIR_OF_TRAVEL] = self.sensors_icon[ARRIVAL_TIME]  = \
                    SENSOR_ICONS[INZONE_HOME]    #['arrival_time_in_home']

            elif self.isin_statzone:
                self.sensors_icon[DIR_OF_TRAVEL] = SENSOR_ICONS[INZONE_STATZONE]

            else:
                self.sensors_icon[DIR_OF_TRAVEL] = SENSOR_ICONS[INZONE]

        # Tracking from a non-home zone, get the icon from the first letter of the tfz
        if is_statzone(self.loc_data_zone):
            pass

        elif self.is_tracking_from_another_zone:
            self.sensors_icon[NEXT_UPDATE] = icon_box(self.sensors[FROM_ZONE])

            self.sensors_icon[ZONE_DISTANCE] = self.sensors_icon[HOME_DISTANCE] = \
                    SENSOR_ICONS[TOWARDS]

            icon = INZONE
            if self.isin_zone:# else TOWARDS
                self.sensors_icon[ARRIVAL_TIME] = SENSOR_ICONS[icon]
            else:
                self.sensors_icon[ARRIVAL_TIME] = icon_box(self.sensors[FROM_ZONE])


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   INFO MESSAGES AND OTHER SUPPORT FUNCTIONSS
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def format_device_tracker_state(self, Zone):
        '''
        Set Device's device_tracker_state_value
        '''
        if is_statzone(self.loc_data_zone):
            if Gb.device_tracker_state_source == 'ic3_fname': return Zone.fname
            if Gb.display_zone_format == 'fname': return Zone.fname
            if Gb.display_zone_format == 'ic3_evlog': return  Zone.dname
            if Gb.display_zone_format == 'zone': return 'stationary'
            return Zone.dname

        elif Gb.device_tracker_state_source == 'ha_gps':
            return None

        else:
            if self.loc_data_zone in STATE_TO_ZONE_BASE: return STATE_TO_ZONE_BASE[self.loc_data_zone]
            if Gb.device_tracker_state_source == 'ic3_evlog': return Zone.dname
            return Zone.fname

        return None

#-------------------------------------------------------------------
    def display_info_msg(self, info_msg=None):
        '''
        Display the info msg in the Device's sensor.[devicename]_info entity.

        Parameters:
            info_msg    - message to display
            append_msg  - True = Append the info_msg to the existing info_msg
                        - False = Only display the info_msg
        Return:
            Message text
        '''

        if info_msg is None:
            info_msg = self.info_msg
        else:
            info_msg = self.info_msg = f"{info_msg}, LastUpdt-{secs_to_time(time_now_secs())}"

        if self.offline_secs > 0:
            info_msg = (f"{RED_STOP}OFFLINE@{format_time_age(self.offline_secs)} "
                        f"({self.device_status}), "
                        f"{self.info_msg}")

        elif self.is_tracking_paused:
            info_msg =  f"{RED_STOP}PAUSED, {self.info_msg}"

        try:
            self.write_ha_sensor_state(INFO, info_msg)
        except:
            pass

        return info_msg


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def log_data_fields(self):

        if self.NearDevice:
            near_devicename = self.NearDevice.devicename
        else:
            near_devicename = 'None'

        log_msg = ( f"Device Status > {self.devicename} > "
                    f"NearbyDevice-{near_devicename}, "
                    f"MobAppZone-{self.mobapp_data_state}, "
                    f"iC3Zone-{self.loc_data_zone}, ")
        if self.FromZone_Home:
            log_msg += (f"Interval-{self.sensors[INTERVAL]}, "
                        f"TravTime-{self.sensors[TRAVEL_TIME]}, "
                        f"Dist-{self.sensors[HOME_DISTANCE]} {Gb.um}, "
                        f"NextUpdt-{self.sensors[NEXT_UPDATE]}, "
                        f"Dir-{self.sensors[DIR_OF_TRAVEL]}, ")
        log_msg += (f"Moved-{self.sensors[MOVED_DISTANCE]}, "
                    f"LastUpdate-{self.sensors[LAST_UPDATE_TIME]}, "
                    f"IntoStatZone@{secs_to_time(self.statzone_timer)}, "
                    f"GPS-{self.loc_data_fgps}, "
                    f"LocAge-{format_age(self.loc_data_secs)}, "
                    f"OldThreshold-{format_timer(self.old_loc_threshold_secs)}, "
                    f"LastEvLogMsg-{secs_to_time(self.last_evlog_msg_secs)}, "
                    f"Battery-{self.format_battery_level_status_source}@"
                    f"{self.format_battery_time}")

        log_debug_msg(log_msg)
