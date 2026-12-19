
from ..global_variables import GlobalVariables as Gb
from ..const            import (ICLOUD3,
                                HHMMSS_ZERO, DATETIME_ZERO, NONE_FNAME, INACTIVE,
                                ICLOUD, MOBAPP, NO_MOBAPP, NO_IOSAPP, HOME,
                                DEVICE_TYPE_INZONE_INTERVALS, IPAD_CELL, WATCH_WIFI,
                                IPHONE, MAC, DEVICE_TYPE_ICONS,
                                BASE,
                                MIN, MAX, STEP, RANGE_UM,
                                IC3LOG_FILENAME,
                                BASE, TRACKED, MONITORED, EXCLUDED, TRACK, MONITOR, )
from ..const_config     import (CONF_PARAMETER_TIME_STR, CONF_PICTURE_WWW_DIRS, CONF_SENSORS_HASH,
                                CONF_FIXED_INTERVAL, CONF_EXIT_ZONE_INTERVAL,
                                CONF_INZONE_INTERVALS, CONF_IC3_VERSION, CONF_ANALYTICS_ENABLED,
                                CONF_EVLOG_CARD_DIRECTORY, CONF_EVLOG_CARD_PROGRAM,
                                CONF_TRAVEL_TIME_FACTOR, CONF_UPDATE_DATE,
                                CONF_VERSION_INSTALL_DATE, CONF_FIRST_SEEN,
                                CONF_PASSWORD, CONF_LOCATE_ALL, CONF_SERVER_LOCATION,
                                CONF_SERVER_LOCATION_NEEDED, CONF_DEVICES, CONF_IC3_DEVICENAME,
                                CONF_FNAME, CONF_UNIT_OF_MEASUREMENT, CONF_TIME_FORMAT,
                                CONF_LOG_LEVEL, CONF_LOG_LEVEL_DEVICES, CONF_DATA_SOURCE,
                                CONF_LOG_ZONES, CONF_APPLE_ACCT, CONF_AADEV_NAME,
                                CONF_APPLE_ACCT, CONF_AADEV_NAME, CONF_AADEV_DEVICE_ID,
                                CONF_USERNAME, CONF_FAMSHR_NAME, CONF_FAMSHR_DEVICE_ID,
                                CONF_MOBILE_APP_DEVICE, CONF_IOSAPP_DEVICE, CONF_TRACKING_MODE,
                                CONF_EXCLUDED_SENSORS, CONF_PICTURE,
                                CONF_INZONE_INTERVAL, CONF_TRACK_FROM_ZONES, CONF_DISPLAY_TEXT_AS,
                                CONF_TRACK_FROM_BASE_ZONE, CF_DEFAULT_IC3_CONF_FILE,
                                DEFAULT_PROFILE_CONF, DEFAULT_TRACKING_CONF, DEFAULT_GENERAL_CONF,
                                DEFAULT_DEVICE_CONF, DEFAULT_SENSORS_CONF,
                                DEFAULT_DEVICE_SENSORS_CONF, RANGE_DEVICE_CONF, RANGE_GENERAL_CONF,
                                CF_PROFILE, CF_DATA, CF_TRACKING, CF_GENERAL, CF_SENSORS,
                                CF_DEVICE_SENSORS, CONF_APPLE_ACCOUNTS, DEFAULT_APPLE_ACCOUNT_CONF,
                                CONF_AUTH_METHODS, CURRENT, PUSH, HWKEY, TEXT, ZONE,
                                CONF_SENSORS_MONITORED_DEVICES, CONF_SENSORS_TRACK_FROM_ZONES,
                                CONF_DEVICE_TYPE, CONF_ICON, CONF_RAW_MODEL, CONF_MODEL, )
from ..const_char       import (RARROW, RARROW2, NLSP4, )
from ..const_sensor      import (SENSOR_DEFINITION, SENSOR_GROUPS, SENSOR_LIST_DISTANCE,
                                SENSOR_FNAME, SENSOR_TYPE, SENSOR_ICON,
                                SENSOR_ATTRS, SENSOR_DEFAULT, SENSOR_LIST_ALWAYS, ICLOUD3_SENSORS,
                                SENSOR_TYPE_RECORDER_EXCLUDE_ATTRS,
                                CONF_NON_TRACKING_GROUPS,
                                )

from ..startup          import start_ic3
from ..utils.utils      import (instr, is_empty, isnot_empty, ordereddict_to_dict, is_between,
                                list_add, list_to_str, list_add, list_del, dict_del, get_string_hash,
                                apple_user, is_password_decode_error, )
from ..utils.messaging  import (log_exception, _evlog, _log, log_info_msg, add_log_file_filter,
                                log_debug_msg, log_warning_msg, post_alert, open_ic3log_file, close_ic3log_file, )
from ..utils.time_util  import (datetime_now, today, )

from ..utils            import entity_reg_util as er_util
from ..utils            import file_io

#--------------------------------------------------------------------
import os
import re
import json
import base64

import logging
# _LOGGER = logging.getLogger(__name__)
_LOGGER = logging.getLogger(f"icloud3")


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   configuration file I/O
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
async def async_load_icloud3_configuration_file():
    return await Gb.hass.async_add_executor_job(load_icloud3_configuration_file)

def load_icloud3_configuration_file():

    # Make the .storage/icloud3 directory if it does not exist
    file_io.make_directory(Gb.ha_storage_icloud3)
    file_io.make_directory(Gb.icloud_cookies_directory)

    if file_io.file_exists(Gb.icloud3_config_filename) is False:
        _LOGGER.info(f"Creating Configuration File-{Gb.icloud3_config_filename}")

        initialize_icloud3_configuration_file()

    success = read_icloud3_configuration_file()
    build_conf_device_sensors_from_conf_sensors()

    if success:
        write_icloud3_configuration_file('_backup')
    else:
        _restore_config_file_from_backup()

    _count_device_tracking_methods_configured()

    Gb.www_evlog_js_directory = Gb.conf_profile[CONF_EVLOG_CARD_DIRECTORY]
    Gb.www_evlog_js_filename  = f"{Gb.www_evlog_js_directory}/{Gb.conf_profile[CONF_EVLOG_CARD_PROGRAM]}"

    return

#-------------------------------------------------------------------------------------------
def read_icloud3_configuration_file(filename_suffix=''):
    '''
    Read the config/.storage/.icloud3.configuration file and extract the
    data into the Global Variables

    Parameters:
        filename_suffix: A suffix added to the filename that allows saving multiple copies of
                            the configuration file
    '''

    try:
        filename = f"{Gb.icloud3_config_filename}{filename_suffix}"
        Gb.conf_file_data = file_io.read_json_file(filename)

        if Gb.conf_file_data == {}:
            return False

        Gb.conf_profile        = Gb.conf_file_data[CF_PROFILE]
        Gb.conf_data           = Gb.conf_file_data[CF_DATA]

        Gb.conf_tracking       = Gb.conf_data[CF_TRACKING]
        Gb.conf_apple_accounts = Gb.conf_tracking.get(CONF_APPLE_ACCOUNTS, [])
        Gb.conf_devices        = Gb.conf_tracking.get(CONF_DEVICES, [])
        Gb.conf_general        = Gb.conf_data[CF_GENERAL]
        Gb.conf_sensors        = Gb.conf_data[CF_SENSORS]
        Gb.conf_device_sensors = Gb.conf_data.get(CF_DEVICE_SENSORS, {})

        Gb.conf_apple_acct_cnt = len(Gb.conf_apple_accounts)

        Gb.log_level           = Gb.conf_general[CONF_LOG_LEVEL]
        start_ic3.set_log_level(Gb.log_level)

        _add_parms_and_check_config_file()
        _resolve_apple_conf_parameter_names()

        return True

    except Exception as err:
        _LOGGER.exception(err)

    return False

#--------------------------------------------------------------------
def write_icloud3_configuration_file(filename_suffix=None, new_file_flag=None):
    '''
    Update the config/.storage/.icloud3.configuration file

    Parameters:
        filename_suffix: A suffix added to the filename that allows saving multiple copies o
                            the configuration file
    '''
    _reconstruct_conf_file()

    try:
        if filename_suffix is None:
            filename_suffix = ''
        filename = f"{Gb.icloud3_config_filename}{filename_suffix}"

        success = file_io.save_json_file(filename, Gb.conf_file_data)

        if new_file_flag is not None:
            file_io.set_write_permission(filename)

    except Exception as err:
        _LOGGER.exception(err)
        return False

    # Update conf_devices devicename index dictionary
    if len(Gb.conf_devices) != len(Gb.conf_devices_idx_by_devicename):
        set_conf_devices_index_by_devicename()

    return success

#--------------------------------------------------------------------
async def async_write_icloud3_configuration_file(filename_suffix=None):
    '''
    Update the config/.storage/.icloud3.configuration file

    Parameters:
        filename_suffix: A suffix added to the filename that allows saving multiple
                            copies of the configuration file
    '''
    _reconstruct_conf_file()

    try:
        if filename_suffix is None: filename_suffix = ''
        filename = f"{Gb.icloud3_config_filename}{filename_suffix}"

        success = await file_io.async_save_json_file(filename, Gb.conf_file_data)
        log_debug_msg(f"Configuration File > Update Successful-{success}")

    except Exception as err:
        _LOGGER.exception(err)
        return False

    # Update conf_devices devicename index dictionary
    if len(Gb.conf_devices) != len(Gb.conf_devices_idx_by_devicename):
        set_conf_devices_index_by_devicename()

    return success

#--------------------------------------------------------------------
def _reconstruct_conf_file():
    '''
    Move the Gb.conf_xxx variables back to the file's actual Gb.conf_file_data/
    Gb.conf_xxx[xxx] dictionary items.

    '''
    Gb.conf_profile[CONF_UPDATE_DATE] = datetime_now()

    encode_all_passwords()

    Gb.conf_tracking[CONF_APPLE_ACCOUNTS] = Gb.conf_apple_accounts
    Gb.conf_tracking[CONF_DEVICES]        = Gb.conf_devices
    Gb.conf_data[CF_TRACKING]             = Gb.conf_tracking
    Gb.conf_data[CF_GENERAL]              = Gb.conf_general
    Gb.conf_data[CF_SENSORS]              = Gb.conf_sensors
    Gb.conf_data[CF_DEVICE_SENSORS]       = Gb.conf_device_sensors

    Gb.conf_file_data[CF_PROFILE]         = Gb.conf_profile
    Gb.conf_file_data[CF_DATA]            = Gb.conf_data

#--------------------------------------------------------------------
def save_config_file_before_reset():
    '''
    Copy the configuration file to 'configuration_before_reset_<datetime>' before the
    Apple Accounts and Devices are removed when iCloud3 is added again. The reset rewrites
    'configuration' and the next startup rewrites 'configuration_backup' from it, so this
    is the only copy that can be used to undo the reset (Issue #729).

    Return:
        The filename of the copy, '' if it could not be saved
    '''
    datetime = datetime_now().replace('-', '.').replace(':', '.').replace(' ', '-')
    reset_filename = f"{Gb.icloud3_config_filename}_before_reset_{datetime}"

    try:
        if file_io.file_exists(Gb.icloud3_config_filename) is False:
            return ''

        file_io.copy_file(Gb.icloud3_config_filename, reset_filename)
        log_info_msg(f"Configuration File > Saved before reset-{reset_filename}")
        return reset_filename

    except Exception as err:
        log_exception(err)

    return ''

#--------------------------------------------------------------------
def _restore_config_file_from_backup():

    datetime = datetime_now().replace('-', '.').replace(':', '.').replace(' ', '-')
    json_errors_filename = f"{Gb.icloud3_config_filename}_errors_{datetime}"
    log_msg = ( f"iCloud3 Error > Configuration file failed to load, JSON Errors were encountered. "
                f"Configuration file with errors was saved to `{json_errors_filename}`. "
                f"Will restore from `configuration_backup` file")
    _LOGGER.warning(log_msg)
    file_io.rename_file(Gb.icloud3_config_filename, json_errors_filename)
    success = read_icloud3_configuration_file('_backup')

    if success:
        log_msg = ("Restore from backup configuration file was successful")
        _LOGGER.warning(log_msg)

        write_icloud3_configuration_file()

    else:
        _LOGGER.error(f"iCloud3{RARROW}Restore from backup configuration file failed")
        _LOGGER.error(f"iCloud3{RARROW}Recreating configuration file with default parameters-"
                        f"{Gb.icloud3_config_filename}")
        initialize_icloud3_configuration_file()

#--------------------------------------------------------------------
def initialize_icloud3_configuration_file():
    build_initial_config_file_structure()
    Gb.conf_file_data = CF_DEFAULT_IC3_CONF_FILE.copy()
    write_icloud3_configuration_file(new_file_flag=True)
    read_icloud3_configuration_file()

#--------------------------------------------------------------------
def _add_parms_and_check_config_file():

    try:
        #Add new parameters, check  parameter settings
        update_config_file_flag = False
        update_config_file_flag = _config_file_check_new_ic3_version() or update_config_file_flag

        update_config_file_flag = _update_profile()                    or update_config_file_flag
        update_config_file_flag = _update_tracking_parameters()        or update_config_file_flag
        update_config_file_flag = _update_general_parameters()         or update_config_file_flag
        update_config_file_flag = _update_sensors()                    or update_config_file_flag

        update_config_file_flag = _update_apple_acct_parameters()      or update_config_file_flag
        update_config_file_flag = _update_device_parameters()          or update_config_file_flag

        update_config_file_flag = _verify_general_parameter_values()   or update_config_file_flag
        update_config_file_flag = _verify_tracking_parameters_values() or update_config_file_flag
        update_config_file_flag = _verify_apple_acct_parameters_values() or update_config_file_flag
        update_config_file_flag = _verify_device_parameters_values()   or update_config_file_flag
        update_config_file_flag = _verify_apple_accts_have_tracked_device() or update_config_file_flag

        if Gb.conf_profile.get(CONF_FIRST_SEEN) == '':
            Gb.conf_profile[CONF_FIRST_SEEN] = datetime_now()
            update_config_file_flag = True

        if update_config_file_flag:
            Gb.conf_profile[CONF_SENSORS_HASH] = ''
            write_icloud3_configuration_file()

        decode_all_passwords()
        build_log_file_filters()
        set_conf_devices_index_by_devicename()

    except Exception as err:
        _LOGGER.exception(err)
        _LOGGER.error(  "iCloud3: An error occured verifying the iCloud3 "
                        "Configuration File. Will continue.")

#--------------------------------------------------------------------
def _resolve_apple_conf_parameter_names():
    '''
    The Apple Account config file parameter names changed in v3.8.0:
        username            --> apple_id
        famshr_devicename   --> appdev_name
        famshr_device_id    --> appdev_device_id

    The new names are used in the code. The old names are retained
    until a later version for compatibility whdn reverting to an
    earlier (v3.7.x) release.

    This keeps everything in sync
    '''

    # Check Apple Account parameters
    cd_idx = -1
    for conf_apple_acct in Gb.conf_apple_accounts.copy():
        cd_idx += 1
        if CONF_USERNAME not in conf_apple_acct:
            continue
        if conf_apple_acct[CONF_APPLE_ACCT] != conf_apple_acct[CONF_USERNAME]:
            conf_apple_acct = sync_apple_id_username_parameter(conf_apple_acct)
            Gb.conf_apple_accounts[cd_idx] = conf_apple_acct

    # Check iCloud3 Device parameters
    cd_idx = -1
    for conf_device in Gb.conf_devices.copy():
        cd_idx += 1
        if CONF_FAMSHR_NAME not in conf_device:
            continue
        if (conf_device[CONF_AADEV_NAME] != conf_device[CONF_FAMSHR_NAME]
                or conf_device[CONF_AADEV_DEVICE_ID] != conf_device[CONF_FAMSHR_DEVICE_ID]):
            conf_device = sync_aadev_name_famshr_parameter(conf_device)
            Gb.conf_devices[cd_idx] = conf_device

#....................................................................
def sync_apple_id_username_parameter(conf_apple_acct):
    # Apple Acct apple_id/username
    try:
        if CONF_USERNAME not in conf_apple_acct:
            return conf_apple_acct

        if conf_apple_acct[CONF_APPLE_ACCT] == '':
            conf_apple_acct[CONF_APPLE_ACCT] = conf_apple_acct[CONF_USERNAME]
        elif conf_apple_acct[CONF_APPLE_ACCT] != conf_apple_acct[CONF_USERNAME]:
            conf_apple_acct[CONF_USERNAME] = conf_apple_acct[CONF_APPLE_ACCT]

    except Exception as err:
        log_exception(err)

    return conf_apple_acct

#....................................................................
def sync_aadev_name_famshr_parameter(conf_device):
    # Apple Device Name
    try:
        if CONF_FAMSHR_NAME not in conf_device:
            return conf_device

        if conf_device[CONF_AADEV_NAME] == 'None':
            conf_device[CONF_AADEV_NAME] = conf_device[CONF_FAMSHR_NAME]
        elif conf_device[CONF_AADEV_NAME] != conf_device[CONF_FAMSHR_NAME]:
            conf_device[CONF_FAMSHR_NAME] = conf_device[CONF_AADEV_NAME]

        # Apple Device ID
        if conf_device[CONF_AADEV_DEVICE_ID] == '':
            conf_device[CONF_AADEV_DEVICE_ID] = conf_device[CONF_FAMSHR_DEVICE_ID]
        elif conf_device[CONF_AADEV_DEVICE_ID] != conf_device[CONF_FAMSHR_DEVICE_ID]:
            conf_device[CONF_FAMSHR_DEVICE_ID] = conf_device[CONF_AADEV_DEVICE_ID]

    except Exception as err:
        log_exception(err)

    return conf_device

#--------------------------------------------------------------------
def set_conf_devices_index_by_devicename():
    '''
    Update the device name index position in the conf_devices parameter.
    This let you access a devices configuration without searching through
    the devices list to get a specific device.

    idx = Gb.conf_devices_idx_by_devicename('gary_iphone')
    conf_device = Gb.conf_devices.index(idx)
    '''
    Gb.conf_devices_idx_by_devicename = {}
    for index, conf_device in enumerate(Gb.conf_devices):
        Gb.conf_devices_idx_by_devicename[conf_device[CONF_IC3_DEVICENAME]] = index

#--------------------------------------------------------------------
def get_conf_device(devicename):
    idx = Gb.conf_devices_idx_by_devicename.get(devicename, -1)
    if idx == -1:
        return None

    return Gb.conf_devices[idx]

#--------------------------------------------------------------------
def build_log_file_filters():

    try:
        aa_idx = 0
        for conf_apple_acct in Gb.conf_apple_accounts:
            aa_idx += 1
            if conf_apple_acct[CONF_APPLE_ACCT] == '':
                continue

            add_log_file_filter(conf_apple_acct[CONF_APPLE_ACCT], f"**{aa_idx}**")
            add_log_file_filter(conf_apple_acct[CONF_APPLE_ACCT].upper(), f"**{aa_idx}**")
            add_log_file_filter(conf_apple_acct[CONF_PASSWORD])
            add_log_file_filter(decode_password(conf_apple_acct[CONF_PASSWORD]))

    except Exception as err:
        _LOGGER.exception(err)

#--------------------------------------------------------------------
def build_initial_config_file_structure():
    '''
    Create the initial data structure of the ic3 config file

    |---profile
    |---data
        |---tracking
            |---devices
        |---general
            |---parameters
        |---sensors
            |---sensor_groups
        |---device_sensors
            |---devices
                |----base
                |----from_zone

    '''

    Gb.conf_profile        = DEFAULT_PROFILE_CONF.copy()
    Gb.conf_tracking       = DEFAULT_TRACKING_CONF.copy()
    Gb.conf_apple_accounts = []
    Gb.conf_devices        = []
    Gb.conf_general        = DEFAULT_GENERAL_CONF.copy()
    Gb.conf_sensors        = DEFAULT_SENSORS_CONF.copy()
    Gb.conf_device_sensors = {}
    Gb.conf_file_data      = CF_DEFAULT_IC3_CONF_FILE.copy()

    Gb.conf_data[CF_TRACKING]       = Gb.conf_tracking
    Gb.conf_data[CF_GENERAL]        = Gb.conf_general
    Gb.conf_data[CF_SENSORS]        = Gb.conf_sensors
    Gb.conf_data[CF_DEVICE_SENSORS] = Gb.conf_device_sensors

    Gb.conf_file_data[CF_PROFILE]  = Gb.conf_profile
    Gb.conf_file_data[CF_DATA]     = Gb.conf_data

    # Verify general parameters and make any necessary corrections
    try:
        if Gb.country_code in ['cn', 'hk']:
            Gb.conf_tracking[CONF_SERVER_LOCATION_NEEDED] = True

        if Gb.config and Gb.config.units['name'] != 'Imperial':
            Gb.conf_general[CONF_UNIT_OF_MEASUREMENT] = 'km'
            Gb.conf_general[CONF_TIME_FORMAT] = '24-hour'

        elif Gb.ha_use_metric:
            Gb.conf_general[CONF_UNIT_OF_MEASUREMENT] = 'km'
            Gb.conf_general[CONF_TIME_FORMAT] = '24-hour'

    except:
        pass

#--------------------------------------------------------------------
def conf_apple_acct(idx_or_apple_id):
    '''
    Extract and return the Apple Account configuration item by it's index or
    by apple_id

    Returns:
        - conf_apple_acct = dictionary item
        - conf_apple_acct_idx = index
                -1 = The apple_id is not in the config. Do not use it to update
                Gb.conf_apple_accounts, a default index would overwrite another acct.
    '''
    try:
        if (len(Gb.conf_apple_accounts) == 0
                and type(idx_or_apple_id) is not str):
            return (DEFAULT_APPLE_ACCOUNT_CONF.copy(), 0)

        # Get conf_apple_acct by it's index
        if type(idx_or_apple_id) is int:
            if is_between(idx_or_apple_id, 0, len(Gb.conf_apple_accounts)-1):
                conf_apple_acct = Gb.conf_apple_accounts[idx_or_apple_id].copy()
                conf_apple_acct[CONF_PASSWORD] = decode_password(conf_apple_acct[CONF_PASSWORD])
                return (conf_apple_acct, idx_or_apple_id)

            else:
                return (DEFAULT_APPLE_ACCOUNT_CONF.copy(), -1)

        # Get conf_apple_acct by it's apple_id
        elif type(idx_or_apple_id) is str:
            if is_empty(Gb.conf_apple_accounts):
                return (DEFAULT_APPLE_ACCOUNT_CONF.copy(), -1)

            conf_apple_acct_idx = -1
            for conf_apple_acct in Gb.conf_apple_accounts:
                conf_apple_acct_idx += 1
                if conf_apple_acct[CONF_APPLE_ACCT] == idx_or_apple_id:
                    # Return the live item, not a copy - AppleAcct and the config_flow update
                    # it in place. The in-memory passwords are already decoded
                    # (decode_all_passwords), encode_all_passwords runs on the config file write.
                    conf_apple_acct[CONF_PASSWORD] = decode_password(conf_apple_acct[CONF_PASSWORD])
                    return (conf_apple_acct, conf_apple_acct_idx)

            return (DEFAULT_APPLE_ACCOUNT_CONF.copy(), -1)

    except Exception as err:
        log_exception(err)
        pass

    return (DEFAULT_APPLE_ACCOUNT_CONF.copy(), 0)


#-------------------------------------------------------------------------------------------
def device_cnts():
    device_cnt          = len(Gb.conf_devices)
    inactive_device_cnt = len([conf_device[CONF_IC3_DEVICENAME]
                                    for conf_device in Gb.conf_devices
                                    if conf_device[CONF_TRACKING_MODE] == INACTIVE])
    inactive_pct        = 0 if device_cnt == 0 else inactive_device_cnt / device_cnt

    return device_cnt, inactive_device_cnt, inactive_pct


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   CONFIGURE THE CONF_DEVICE_SENSORS DICTIONARY FRO CONF_SENSORS
#   HANDLE VARIOUS EXCLUDED SENSORS LIST TASKS
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
async def async_build_conf_device_sensors_from_conf_sensors():

    rebuild_flag = build_conf_device_sensors_from_conf_sensors()
    if rebuild_flag is False:
        return

    await async_write_icloud3_configuration_file()

#--------------------------------------------------------------------
def build_conf_device_sensors_from_conf_sensors():

    if (CF_DEVICE_SENSORS not in Gb.conf_data
            or BASE in Gb.conf_device_sensors):
        Gb.conf_profile[CONF_SENSORS_HASH] = '*'

    conf_sensors_hash = get_string_hash(str(Gb.conf_sensors))
    if (Gb.conf_profile[CONF_SENSORS_HASH] == conf_sensors_hash
            and isnot_empty(Gb.conf_device_sensors)):
        return False

    validate_and_correct_excluded_sensors_list()

    Gb.conf_device_sensors = DEFAULT_DEVICE_SENSORS_CONF.copy()
    Gb.conf_device_sensors[TRACK]   = get_tracked_sensors_from_conf_sensors()
    Gb.conf_device_sensors[MONITOR] = get_monitored_sensors_from_conf_sensors()
    Gb.conf_device_sensors[CONF_TRACK_FROM_ZONES] = get_from_zone_sensors_from_conf_sensors()
    Gb.conf_device_sensors[CONF_EXCLUDED_SENSORS] = get_excluded_sensors()

    log_msg  = (f"Device Sensors List > Rebuilt:"
                f"{NLSP4}SENSORS:"
                f"{NLSP4}{Gb.conf_device_sensors}")
    log_info_msg(log_msg)

    # post_event('Sensors List > Sensor Change Detected, Base List Rebuilt')

    return True

#--------------------------------------------------------------------
def get_tracked_sensors_from_conf_sensors(sensors_list=None):
    '''
    Extract tracked sensors from configuration file
    '''
    try:
        if sensors_list is None:
            sensors_list = Gb.conf_sensors

        sensors = SENSOR_LIST_ALWAYS.copy()
        sensors_from_conf = []
        for sensor_group, sensor_list in sensors_list.items():
            if sensor_group not in CONF_NON_TRACKING_GROUPS:
                sensors_from_conf.extend(sensor_list)

        for sensor in sensors_from_conf:
            if sensor not in SENSOR_DEFINITION:
                continue

            if sensor in SENSOR_GROUPS:
                list_add(sensors, SENSOR_GROUPS[sensor])
            else:
                list_add(sensors, sensor)

        if 'last_zone' in sensors:
            if 'zone' not in sensors_list[ZONE]:   list_del(sensors, 'last_zone')
            if 'zone_name' in sensors_list[ZONE]:  list_add(sensors, 'last_zone_name')
            if 'zone_fname' in sensors_list[ZONE]: list_add(sensors, 'last_zone_fname')

        sensors.sort()

    except Exception as err:
        log_exception(err)

    return sensors

#--------------------------------------------------------------------
def get_monitored_sensors_from_conf_sensors():
    '''
    Extract monitored sensors from configuration file
    '''
    try:
        if is_empty(Gb.conf_sensors[CONF_SENSORS_MONITORED_DEVICES]):
            return []

        sensors = []
        for md_sensor in Gb.conf_sensors[CONF_SENSORS_MONITORED_DEVICES]:
            sensor = md_sensor[3:]

            if md_sensor in SENSOR_GROUPS:
                sensors.extend(SENSOR_GROUPS[md_sensor])
            elif sensor in SENSOR_DEFINITION:
                sensors.append(sensor)

        sensors = list(set(sensors))
        sensors.sort()

    except Exception as err:
        log_exception(err)

    return sensors

#--------------------------------------------------------------------
def get_from_zone_sensors_from_conf_sensors():
    '''
    Extract track_from_zone sensors from configuration file
    '''
    try:
        if is_empty(Gb.conf_sensors[CONF_SENSORS_TRACK_FROM_ZONES]):
            return []

        sensors = []
        for tfz_sensor in Gb.conf_sensors[CONF_SENSORS_TRACK_FROM_ZONES]:
            sensor = tfz_sensor[4:]

            if tfz_sensor in SENSOR_GROUPS:
                sensors.extend(SENSOR_GROUPS[tfz_sensor])
            elif sensor in SENSOR_DEFINITION:
                sensors.append(sensor)

        sensors = list(set(sensors))
        sensors.sort()

    except Exception as err:
        log_exception(err)

    return sensors

#--------------------------------------------------------------------
def get_disabled_sensors_list():
    er_util.scan_entity_reg_for_icloud3_items()
    if 'disabled' not in Gb.entity_reg_items_by_status:
        return []

    disabled_sensors = []
    for devicename, device_sensors in Gb.entity_reg_items_by_status['disabled'].items():
        for sensor, sensor_data_item in list(device_sensors.items()):
            list_add(disabled_sensors, sensor_data_item['entity_id'].split('.')[1])

    return disabled_sensors

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   EXCLUDED SENSORS LIST SUPPORT FUNCTIONS
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
def get_excluded_sensors():
    '''
    Extract a list of devicename_sensors from the excluded sensors in
    Gb.conf_sensors[CONF_EXCLUDED_SENSORS]
    devicename_sensors

    "Gary-AirPods Battery (gary_airpods_battery)" --> gary_airpods_battery

    Return:
        - List of devicename_sensors from Gb.conf_sensors[CONF_EXCLUDED_SENSORS]
    '''
    if is_empty(Gb.conf_sensors[CONF_EXCLUDED_SENSORS]):
        return []

    devicename_sensors = []
    for fname_devicename_sensor in Gb.conf_sensors[CONF_EXCLUDED_SENSORS]:
        devicename_sensor = get_excluded_sensor_devicename_sensor(fname_devicename_sensor)
        list_add(devicename_sensors, devicename_sensor)

    return devicename_sensors

#-------------------------------------------------------------------------------------------
def get_excluded_sensor_devicename_sensor(fname_devicename_sensor):
    if instr(fname_devicename_sensor, '(') is False:
        devicename_sensor = fname_devicename_sensor

    else:
        devicename_sensor = fname_devicename_sensor.split('(')[1]
        devicename_sensor += ')'
        devicename_sensor = devicename_sensor.split(')')[0]
    return devicename_sensor

#-------------------------------------------------------------------------------------------
def rebuild_excluded_sensors_fname_sensors_list(devicename_sensors=None):
    '''
    Build the list of excluded sensors fname (devicename_sensor) from a list of
    devicename_sensors

    gary_airpods_battery --> "Gary-AirPods Battery (gary_airpods_battery)"

    Return:
        - List of fname_devicename_sensors for Gb.conf_sensors[CONF_EXCLUDED_SENSORS]
    '''
    if devicename_sensors is None:
        devicename_sensors = get_excluded_sensors()

    fnames_by_devicename = {conf_device[CONF_IC3_DEVICENAME]: conf_device[CONF_FNAME]
                                    for conf_device in Gb.conf_devices}

    fname_devicename_sensors = []
    excluded_list_changed = False
    for devicename_sensor in devicename_sensors:
        devicename, sensor = er_util.get_devicename_sensor_base(devicename_sensor)

        fname_devicename_sensor = (f"{fnames_by_devicename.get(devicename, devicename)} "
                                    f"{get_sensor_fname(sensor)} "
                                    f"({devicename_sensor})")
        list_add(fname_devicename_sensors, fname_devicename_sensor)

    if Gb.conf_sensors[CONF_EXCLUDED_SENSORS] != fname_devicename_sensors:
        excluded_list_changed = True
        Gb.conf_sensors[CONF_EXCLUDED_SENSORS] = fname_devicename_sensors
        Gb.conf_device_sensors[CONF_EXCLUDED_SENSORS] = devicename_sensors

    return excluded_list_changed

#.........................................................................................
def get_sensor_fname(sensor):
    try:
        return SENSOR_DEFINITION[sensor][SENSOR_FNAME]

    except:
        return sensor.replace('_', ' ').title()

#-------------------------------------------------------------------------------------------
def validate_and_correct_excluded_sensors_list():
    '''
    The excluded sensors list has the fname and the devicename_sensors to be excluded,
    i.e., fname_devicename_sensor = "Lillian-iPad BatteryStatus (lillian_ipad_battery_status)"

    Make sure that the devicename is still being tracked. If not, remove the item from the list.
    '''

    devicenames = [conf_device[CONF_IC3_DEVICENAME]
                        for conf_device in Gb.conf_devices]

    devicename_sensors = get_excluded_sensors()

    valid_devicename_sensors = []
    excluded_list_changed = False
    for devicename_sensor in devicename_sensors:
        devicename, sensor = er_util.get_devicename_sensor_base(devicename_sensor)
        if devicename in devicenames:
            list_add(valid_devicename_sensors, devicename_sensor)

    excluded_list_changed = rebuild_excluded_sensors_fname_sensors_list(valid_devicename_sensors)

    return excluded_list_changed



#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   Verify various configuration file parameters
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
def _count_device_tracking_methods_configured():
    '''
    Count the number of devices that have been configured for the icloud,
    fmf and Mobile App tracking methods. This will be compared to the actual
    number of devices returned from iCloud during setup in AppleAcct. Sometmes,
    iCloud does not return all devices in the iCloud list and a refresh/retry
    is needed.
    '''
    try:
        Gb.conf_icloud_device_cnt = 0
        Gb.conf_mobapp_device_cnt = 0

        for conf_device in Gb.conf_devices:
            if conf_device[CONF_TRACKING_MODE] == INACTIVE:
                continue

            if conf_device[CONF_AADEV_NAME].startswith(NONE_FNAME) is False:
                Gb.conf_icloud_device_cnt += 1

            if conf_device[CONF_MOBILE_APP_DEVICE].startswith(NONE_FNAME) is False:
                Gb.conf_mobapp_device_cnt += 1

    except Exception as err:
        _LOGGER.exception(err)

#--------------------------------------------------------------------
def _config_file_check_new_ic3_version():
    '''
    Check to see if this is a new iCloud3 version
    '''
    new_icloud3_version_flag = False
    new_version_copy_filename = None

    if Gb.conf_profile[CONF_IC3_VERSION] != Gb.version:
        config_filename = f'_v{Gb.conf_profile[CONF_IC3_VERSION]}_{today()}'
        write_icloud3_configuration_file(config_filename)
        new_version_copy_filename = f"configuration{config_filename}"

        Gb.conf_profile[CONF_IC3_VERSION] = Gb.version
        Gb.conf_profile[CONF_VERSION_INSTALL_DATE] = datetime_now()
        new_icloud3_version_flag = True

    elif Gb.conf_profile[CONF_VERSION_INSTALL_DATE] == DATETIME_ZERO:
        Gb.conf_profile[CONF_VERSION_INSTALL_DATE] = datetime_now()
        new_icloud3_version_flag = True

    if (CONF_FIRST_SEEN in Gb.conf_profile
                and Gb.conf_profile[CONF_FIRST_SEEN] == ''):
        Gb.conf_profile[CONF_FIRST_SEEN] = datetime_now()

    # Move the version copy (and any left by older versions) to the .archive directory
    _archive_config_file_version_copies(new_version_copy_filename)

    return new_icloud3_version_flag

#--------------------------------------------------------------------
CONFIG_VERSION_COPIES_KEEP_CNT = 5
CONFIG_VERSION_COPY_RE = re.compile(r'^configuration_v(?P<version>[^_]+)_\d{4}-\d{2}-\d{2}$')
VERSION_RE             = re.compile(r'^(?P<base>\d+(?:\.\d+)*)(?:-?b(?P<beta>\d+))?$')

def _archive_config_file_version_copies(new_version_copy_filename=None):
    '''
    The configuration file is copied to 'configuration_v<old_version>_<date>' when a
    new iCloud3 version is installed. Keep these copies in .storage/icloud3/.archive:
        - Move any copies in .storage/icloud3 to the .archive directory
        - When a new version was installed (new_version_copy_filename is set), delete
            the beta version copies of previous versions (3.8.4-bN copies are deleted
            when 3.8.4 or 3.8.5-bN is installed, kept while 3.8.4-bN is running). The
            copy that was just made (new_version_copy_filename) is always kept.
        - Keep the newest 5 release version copies, delete the older ones. Beta
            copies are not part of the 5.

    Only the 'configuration_v...' version copies are touched. Other files in the
    .archive directory (manual copies) are left alone.
    '''
    try:
        storage_dir = Gb.ha_storage_icloud3
        archive_dir = os.path.join(storage_dir, '.archive')

        storage_copies = [filename for filename in file_io.get_directory_files(storage_dir)
                                if CONFIG_VERSION_COPY_RE.match(filename)]

        if storage_copies:
            file_io.make_directory(archive_dir)
            for filename in storage_copies:
                file_io.move_files( os.path.join(storage_dir, filename),
                                    os.path.join(archive_dir, filename))
                log_info_msg(f"iCloud3 Config File Copy > Moved to .archive, {filename}")

        if file_io.directory_exists(archive_dir) is False:
            return

        running_base, running_is_beta = _version_base_beta(Gb.version)
        release_copies = []

        for filename in file_io.get_directory_files(archive_dir):
            match = CONFIG_VERSION_COPY_RE.match(filename)
            if match is None:
                continue

            copy_base, copy_is_beta = _version_base_beta(match['version'])
            if copy_base is None:
                continue

            if copy_is_beta is False:
                release_copies.append(filename)

            # Beta copy of a previous version, the new version was just installed
            elif (new_version_copy_filename is not None
                    and filename != new_version_copy_filename
                    and running_base is not None
                    and (copy_base < running_base
                        or (copy_base == running_base and running_is_beta is False))):
                file_io.delete_file(os.path.join(archive_dir, filename))
                log_info_msg(f"iCloud3 Config File Copy > Deleted beta version copy, {filename}")

        # Keep the newest release copies (the file's modified time, it is kept when moved)
        release_copies.sort(key=lambda filename: os.path.getmtime(os.path.join(archive_dir, filename)),
                            reverse=True)
        for filename in release_copies[CONFIG_VERSION_COPIES_KEEP_CNT:]:
            file_io.delete_file(os.path.join(archive_dir, filename))
            log_info_msg(f"iCloud3 Config File Copy > Deleted old copy, {filename}")

    except Exception as err:
        log_exception(err)

#--------------------------------------------------------------------
def _version_base_beta(version):
    '''
    Split a version ('3.8.4', '3.8.4-b5') into its base version tuple ((3, 8, 4)) and
    a beta flag. Return (None, False) if the version can not be parsed.
    '''
    match = VERSION_RE.match(version)
    if match is None:
        return None, False

    return tuple(int(n) for n in match['base'].split('.')), match['beta'] is not None

#--------------------------------------------------------------------
def _verify_general_parameter_values():
    '''
    Check the min and max value of the items that have a range in config_flow to make
    sure the actual value in the config file is within the min-max range
    '''
    try:
        range_errors = {}
        update_configuration_flag = False

        range_errors.update({pname: DEFAULT_GENERAL_CONF.get(pname, range[MIN])
                            for pname, range in RANGE_GENERAL_CONF.items()
                            if Gb.conf_general[pname] < range[MIN]})
        range_errors.update({pname: DEFAULT_GENERAL_CONF.get(pname, range[MAX])
                            for pname, range in RANGE_GENERAL_CONF.items()
                            if Gb.conf_general[pname] > range[MAX]})
        update_configuration_flag = (range_errors != {})

        for pname, pvalue in range_errors.items():
            log_info_msg(   f"iCloud3 Config Parameter out of range, resetting to valid value, "
                            f"Parameter-{pname}, From-{Gb.conf_general[pname]}, To-{pvalue}")
            Gb.conf_general[pname] = pvalue

        trav_time_factor = Gb.conf_general[CONF_TRAVEL_TIME_FACTOR]
        if Gb.conf_general[CONF_TRAVEL_TIME_FACTOR] in [.25, .33, .5, .66, .75]:
            pass
        elif Gb.conf_general[CONF_TRAVEL_TIME_FACTOR] < .3:
            Gb.conf_general[CONF_TRAVEL_TIME_FACTOR] = .25
        elif Gb.conf_general[CONF_TRAVEL_TIME_FACTOR] < .4:
            Gb.conf_general[CONF_TRAVEL_TIME_FACTOR] = .33
        elif Gb.conf_general[CONF_TRAVEL_TIME_FACTOR] < .6:
            Gb.conf_general[CONF_TRAVEL_TIME_FACTOR] = .5
        elif Gb.conf_general[CONF_TRAVEL_TIME_FACTOR] < .7:
            Gb.conf_general[CONF_TRAVEL_TIME_FACTOR] = .66
        else:
            Gb.conf_general[CONF_TRAVEL_TIME_FACTOR] = .75
        if trav_time_factor != Gb.conf_general[CONF_TRAVEL_TIME_FACTOR]:
            update_configuration_flag = True

        return update_configuration_flag

    except Exception as err:
        _LOGGER.exception(err)

#--------------------------------------------------------------------
def _verify_tracking_parameters_values():
    '''
    Cycle thru the conf_devices and verify that the settings are valid
    '''
    update_configuration_flag = False

    if instr(Gb.conf_tracking[CONF_DATA_SOURCE], 'famshr'):
        Gb.conf_tracking[CONF_DATA_SOURCE] = Gb.conf_tracking[CONF_DATA_SOURCE].replace('famshr', ICLOUD)
        Gb.conf_tracking[CONF_DATA_SOURCE] = Gb.conf_tracking[CONF_DATA_SOURCE].replace('mobapp', MOBAPP)
        Gb.conf_tracking[CONF_DATA_SOURCE] = Gb.conf_tracking[CONF_DATA_SOURCE].replace(' ', '')
        update_configuration_flag = True

    return update_configuration_flag

#--------------------------------------------------------------------
def _verify_apple_acct_parameters_values():
    '''
    Cycle thru the conf_apple_accounts and verify that the settings are valid
    '''
    update_configuration_flag = False

    for conf_apple_acct in Gb.conf_apple_accounts:
        conf_auth_methods = conf_apple_acct[CONF_AUTH_METHODS]
        current_method    = conf_auth_methods[CURRENT]

        if (current_method == 'text' and 'text_1' in conf_auth_methods):
            current_method = 'text_1'
        # 'push' is not an auth_methods key, it is always valid
        if current_method != PUSH and current_method not in conf_auth_methods:
            current_method = PUSH
        if (current_method != HWKEY and conf_auth_methods.get(HWKEY, '') != ''):
            current_method = HWKEY

        if current_method != conf_auth_methods[CURRENT]:
            conf_auth_methods[CURRENT] = current_method
            update_configuration_flag = True

    return update_configuration_flag

#--------------------------------------------------------------------
def _verify_device_parameters_values():
    '''
    Cycle thru the conf_devices and verify that the settings are valid
    '''
    update_configuration_flag = False

    for conf_device in Gb.conf_devices:
        if conf_device[CONF_PICTURE] == '':
            conf_device[CONF_PICTURE] = 'None'
            update_configuration_flag = True
        if conf_device[CONF_INZONE_INTERVAL] < 5:
            conf_device[CONF_INZONE_INTERVAL] = 5
            update_configuration_flag = True
        if conf_device[CONF_LOG_ZONES]== []:
            conf_device[CONF_LOG_ZONES] = ['none']
            update_configuration_flag = True
        if conf_device[CONF_TRACK_FROM_ZONES] == []:
            conf_device[CONF_TRACK_FROM_ZONES] = [HOME]
            update_configuration_flag = True
        if is_between(conf_device[CONF_FIXED_INTERVAL], 1, 2):
            conf_device[CONF_FIXED_INTERVAL] = 3.0
            update_configuration_flag = True

    return update_configuration_flag

#--------------------------------------------------------------------
def _verify_apple_accts_have_tracked_device():
    '''
    Startup check (config file load). See verify_apple_accts_have_tracked_device.

    Return:
        True  - A device was changed, the configuration file needs to be updated
    '''
    changed_msgs = verify_apple_accts_have_tracked_device()
    for changed_msg in changed_msgs:
        log_warning_msg(changed_msg)

    # The Event Log does not exist yet when the config file is loaded at HA startup
    # (__init__). They are posted in Stage 1 (post_tracked_device_alerts).
    tracked_device_alert_msgs.extend(changed_msgs)

    return changed_msgs != []

#--------------------------------------------------------------------
tracked_device_alert_msgs = []

def post_tracked_device_alerts():
    '''
    Post the startup tracking mode changes (_verify_apple_accts_have_tracked_device)
    on the Event Log. Called in Stage 1 after the Event Log is set up.
    '''
    for alert_msg in tracked_device_alert_msgs:
        post_alert(alert_msg)

    tracked_device_alert_msgs.clear()

#--------------------------------------------------------------------
def verify_apple_accts_have_tracked_device(changed_devicename=None):
    '''
    An Apple Account with Monitored devices must have at least one Tracked device
    (an account whose devices are all Inactive, or with no devices, is ok). An account is only
    refreshed when one of its tracked devices needs a location. Without one, its
    token expires and every refresh needs a Password signin (keep alive, retries).

    A Monitored device uses the data refreshed by a Tracked device in the same Apple
    Acct. If an Apple Acct has Monitored devices but no Tracked ones, change the
    tracking mode of one of the Monitored devices (an iPhone, then an iPad, then any
    other device) to Tracked. An Apple Acct whose devices are all Inactive (or has no
    devices) is ok, it is logged into to get its device list but is not refreshed.
    The user can reassign Tracked to another device in Configure. This is done at
    startup and when Configure
    updates the configuration file (step_common.async_write_icloud3_configuration_file).

    changed_devicename:
        The device just changed in Configure (Monitor, Inactive, Apple Acct). Another
        device is selected before it so the user's change is not undone, it is only
        used when it is the Apple Acct's only device.

    Return:
        [msgs] - A message for each device that was changed. The conf_devices were
                updated but the configuration file was not written.
    '''
    DEVICE_TYPE_PRIORITY = ['iphone', 'ipad']

    changed_msgs = []

    try:
        for conf_apple_acct in Gb.conf_apple_accounts:
            apple_id = conf_apple_acct.get(CONF_USERNAME, '')
            if is_empty(apple_id):
                continue

            acct_conf_devices = [conf_device
                                    for conf_device in Gb.conf_devices
                                    if (conf_device.get(CONF_APPLE_ACCT) == apple_id
                                        and conf_device.get(CONF_AADEV_NAME, NONE_FNAME)
                                                .startswith(NONE_FNAME) is False)]

            # No devices are assigned to it or they are all Inactive, it is not refreshed
            if (acct_conf_devices == []
                    or [conf_device for conf_device in acct_conf_devices
                            if conf_device.get(CONF_TRACKING_MODE) == TRACK]):
                continue

            acct_conf_devices = [conf_device for conf_device in acct_conf_devices
                                    if conf_device.get(CONF_TRACKING_MODE) == MONITOR]
            if acct_conf_devices == []:
                continue

            def _priority(conf_device):
                device_type = str(conf_device.get(CONF_DEVICE_TYPE, '')).lower()
                changed_idx = 1 if conf_device.get(CONF_IC3_DEVICENAME) == changed_devicename else 0
                type_idx = (DEVICE_TYPE_PRIORITY.index(device_type)
                                if device_type in DEVICE_TYPE_PRIORITY
                                else len(DEVICE_TYPE_PRIORITY))
                return (changed_idx, type_idx)

            conf_device = min(acct_conf_devices, key=_priority)
            old_tracking_mode = conf_device.get(CONF_TRACKING_MODE)
            conf_device[CONF_TRACKING_MODE] = TRACK

            changed_msgs.append(
                    f"Apple Acct > {apple_user(apple_id)}, An Apple Account must have at "
                    f"least one Tracked device when it has Monitored devices. The tracking mode of "
                    f"{conf_device.get(CONF_FNAME)} ({conf_device.get(CONF_IC3_DEVICENAME)}) "
                    f"was changed from {str(old_tracking_mode).title()} to Tracked. "
                    f"It can be reassigned to another device in Configure > iCloud3 Devices")

    except Exception as err:
        log_exception(err)

    return changed_msgs

def _hhmmss_to_minutes(hhmmss):
        hhmmss_parts = hhmmss.split(':')
        return int(hhmmss_parts[0])*60 + int(hhmmss_parts[1])

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   Add parameters to the configuration file
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
def _update_profile():
    '''
    Update Gb.conf_profile with new fields
    '''

    Gb.conf_profile, del_items = _delete_items_from_conf_dict(Gb.conf_profile, DEFAULT_PROFILE_CONF)
    Gb.conf_profile, new_items = _insert_items_into_conf_dict(Gb.conf_profile, DEFAULT_PROFILE_CONF)

    if new_items or del_items:
        log_info_msg(   f"Updated Configuration File items (Profile), "
                        f"Added-{new_items}, Deleted-{del_items})")
        return True

#--------------------------------------------------------------------
def _update_sensors():
    '''
    Update Gb.conf_sensors with new fields
    '''

    Gb.conf_sensors, del_items = _delete_items_from_conf_dict(Gb.conf_sensors, DEFAULT_SENSORS_CONF)
    Gb.conf_sensors, new_items = _insert_items_into_conf_dict(Gb.conf_sensors, DEFAULT_SENSORS_CONF)

    if new_items or del_items:
        log_info_msg(   f"Updated Configuration File items (Sensors), "
                        f"Added-{new_items}, Deleted-{del_items})")
        return True

#-------------------------------------------------------------------
def _update_tracking_parameters():
    '''
    Update Gb.conf_tracking with new fields
    '''
    Gb.conf_tracking, del_items = _delete_items_from_conf_dict(Gb.conf_tracking, DEFAULT_TRACKING_CONF)
    Gb.conf_tracking, new_items = _insert_items_into_conf_dict(Gb.conf_tracking, DEFAULT_TRACKING_CONF)

    if new_items or del_items:
        log_info_msg(   f"Updated Configuration File items (Tracking), "
                        f"Added-{new_items}, Deleted-{del_items})")

        return True

#--------------------------------------------------------------------
def _update_apple_acct_parameters():
    '''
    Update Gb.conf_apple_account with new fields
    '''

    update_flag = False
    cd_idx = -1
    conf_apple_accts = Gb.conf_apple_accounts.copy()
    for conf_apple_acct in conf_apple_accts:
        cd_idx += 1

        try:
            # v3.6-Change hwkey from list to str, delete hwkey_1 & hwkey_2
            if CONF_AUTH_METHODS in conf_apple_acct:
                conf_auth_methods = conf_apple_acct[CONF_AUTH_METHODS]

                if (HWKEY in conf_auth_methods and type(conf_auth_methods[HWKEY]) != str):
                    dict_del(conf_auth_methods, HWKEY)
                dict_del(conf_auth_methods, 'hwkey_1')
                dict_del(conf_auth_methods, 'hwkey_2')

                if 'current' not in conf_auth_methods:
                    conf_auth_methods[CURRENT] = conf_auth_methods.get('last_method', PUSH)
                    dict_del(conf_auth_methods, 'last_method')

                if HWKEY not in conf_auth_methods:
                    conf_auth_methods[HWKEY] = ''
                update_flag = True

        except Exception as err:
            log_exception(err)
            #continue

        conf_apple_acct, del_items = _delete_items_from_conf_dict(conf_apple_acct, DEFAULT_APPLE_ACCOUNT_CONF)
        conf_apple_acct, new_items = _insert_items_into_conf_dict(conf_apple_acct, DEFAULT_APPLE_ACCOUNT_CONF)

        if new_items or del_items:
            log_info_msg(   f"Updated Configuration File items (Apple Acct), "
                            f"{apple_user(conf_apple_acct[CONF_APPLE_ACCT])}, "
                            f"Added-{new_items}, Deleted-{del_items})")

            Gb.conf_apple_accounts[cd_idx] = conf_apple_acct

    return update_flag

#--------------------------------------------------------------------
def _update_device_parameters():
    '''
    Update Gb.conf_device with new fields
    '''
    cd_idx = -1
    update_flag = False
    conf_devices = Gb.conf_devices.copy()
    for conf_device in conf_devices:
        cd_idx += 1

        conf_device, del_items = _delete_items_from_conf_dict(conf_device, DEFAULT_DEVICE_CONF)
        conf_device, new_items = _insert_items_into_conf_dict(conf_device, DEFAULT_DEVICE_CONF)

        if new_items or del_items:
            update_flag = True
            log_info_msg(   f"Updated Configuration File items (Device), "
                            f"{conf_device[CONF_IC3_DEVICENAME]}, "
                            f"Added-{new_items}, Deleted-{del_items})")

        # v3.8.2 - Macs were set up as an iPhone. Apple's deviceClass ('MacBookPro') is not
        # in DEVICE_TYPE_NAMES. The raw_model/model fields are from Apple and are correct
        if (conf_device[CONF_DEVICE_TYPE] != MAC
                and (conf_device[CONF_RAW_MODEL].startswith(('Mac', 'iMac'))
                    or conf_device[CONF_MODEL].startswith(('Mac', 'iMac')))):
            old_device_type = conf_device[CONF_DEVICE_TYPE]
            conf_device[CONF_DEVICE_TYPE] = MAC
            if conf_device[CONF_ICON] == DEVICE_TYPE_ICONS[IPHONE]:
                conf_device[CONF_ICON] = DEVICE_TYPE_ICONS[MAC]
            update_flag = True
            log_info_msg(   f"Updated Configuration File items (Device), "
                            f"{conf_device[CONF_IC3_DEVICENAME]}, "
                            f"DeviceType-{old_device_type}{RARROW}{MAC}, "
                            f"Model-{conf_device[CONF_RAW_MODEL]}")

        Gb.conf_devices[cd_idx] = conf_device

    return update_flag

#-------------------------------------------------------------------
def _update_general_parameters():
    '''
    Update Gb.conf_general with new fields
    '''
    update_flag = False
    Gb.conf_general, del_items = _delete_items_from_conf_dict(Gb.conf_general, DEFAULT_GENERAL_CONF)
    Gb.conf_general, new_items = _insert_items_into_conf_dict(Gb.conf_general, DEFAULT_GENERAL_CONF)

    if 'all' in Gb.conf_general[CONF_LOG_LEVEL_DEVICES]:
        list_del(Gb.conf_general[CONF_LOG_LEVEL_DEVICES], 'all')
        list_add(Gb.conf_general[CONF_LOG_LEVEL_DEVICES], TRACK)
        update_flag = True

    inzone_intervals = {device_type: interval for device_type, interval in DEVICE_TYPE_INZONE_INTERVALS.items()
                                        if device_type not in Gb.conf_general[CONF_INZONE_INTERVALS]}
    if isnot_empty(inzone_intervals):
        new_items = True
        for device_type, interval in inzone_intervals.items():
            Gb.conf_general[CONF_INZONE_INTERVALS][device_type] = interval

    if new_items or del_items or update_flag:
        log_info_msg(   f"Updated Configuration File items (General), "
                        f"Added-{new_items}, Deleted-{del_items})")
        return True

#--------------------------------------------------------------------
def _insert_items_into_conf_dict(dest_dict, source_dict):
    dest_dict_items = list(dest_dict.items())
    src_keys = list(source_dict.keys())
    new_items = []

    for i, key in enumerate(src_keys):
        if key in dest_dict:
            continue  # already present, nothing to do

        # find the next key (in source order) that already exists in dest_dict
        new_items.append(key)
        insert_before_key = next(
            (k for k in src_keys[i + 1:] if k in dest_dict), None)

        if insert_before_key is not None:
            pos = next(idx  for idx, (k, _) in enumerate(dest_dict_items)
                            if k == insert_before_key)
            dest_dict_items.insert(pos, (key, source_dict[key]))
        else:
            dest_dict_items.append((key, source_dict[key]))  # no anchor found, append at end

    return dict(dest_dict_items), new_items

#--------------------------------------------------------------------
def _delete_items_from_conf_dict(conf_item, default_conf_item):
    '''
    Cycle through the configuration dictionary and identify items that are
    no longer being used.

    Return:
        conf_item - An updated conf_item
        were_items_deleted - True/False
    '''

    del_items = [item   for item in conf_item
                        if item not in default_conf_item]

    if is_empty(del_items):
        return conf_item, []

    for item in del_items:
        dict_del(conf_item, item)

    return conf_item, del_items

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   Password encode/decode functions
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
def encode_all_passwords():

    try:
        for apple_acct in Gb.conf_apple_accounts:
            apple_acct[CONF_PASSWORD] = encode_password(apple_acct[CONF_PASSWORD])
    except:
        pass

#--------------------------------------------------------------------
def decode_all_passwords():
    '''
    Decode the Apple Acct passwords into Gb.AppleAcct_password_by_apple_id.

    A password that can not be decoded (the configuration file was edited or is
    corrupted) is added to Gb.upw_decode_error_apple_ids. It is not sent to Apple,
    ValidateAppleAcctUPW sets its upw code to 401.2, the Apple Acct is not logged
    into and a Repairs issue is created so the password can be entered again.
    '''
    Gb.upw_decode_error_apple_ids = set()

    try:
        for apple_acct in Gb.conf_apple_accounts:
            apple_id = apple_acct[CONF_APPLE_ACCT]
            password = apple_acct[CONF_PASSWORD]
            Gb.AppleAcct_password_by_apple_id[apple_id] = decode_password(password)

            if is_password_decode_error(password):
                Gb.upw_decode_error_apple_ids.add(apple_id)
                _LOGGER.error(  f"iCloud3: {apple_user(apple_id)}, The Apple Account password "
                                f"in the iCloud3 configuration file can not be decoded")

    except Exception as err:
        _LOGGER.exception(err)

#--------------------------------------------------------------------
def encode_password(password):
    '''
    Determine if the password is encoded.

    Return:
        Decoded password
    '''
    try:
        if (password == ''
                or Gb.is_password_encoded is False
                or password.startswith('««')
                or password.endswith('»»')):
            return password

        elif password is None:
            return ''

        return f"««{base64_encode(password)}»»"

    except Exception as err:
        _LOGGER.exception(err)
        password = password.replace('«', '').replace('»', '')
        return password

def base64_encode(password):
    """
    Encode the string via base64 encoder
    """
    # encoded = base64.urlsafe_b64encode(string)
    # return encoded.rstrip("=")

    try:
        # utf-8, not ascii, so a password with a non-ascii character is encoded. An
        # ascii password encodes the same either way.
        password_bytes = password.encode('utf-8')
        base64_bytes = base64.b64encode(password_bytes)
        return base64_bytes.decode('ascii')

    except Exception as err:
        _LOGGER.exception(err)
        password = password.replace('«', '').replace('»', '')
        return password

#--------------------------------------------------------------------
def decode_password(password):
    '''
    Determine if the password is encoded.

    Return:
        Decoded password
        The encoded password unchanged if it can not be decoded (is_password_decode_error).
        Stripping the '««»»' would turn it into a plain text password that is
        encoded again as a different, valid looking one.
    '''
    try:
        # If the password in the configuration file is not encoded (no '««' or '»»')
        # and it should be encoded, save the configuration file which will encode it
        if (Gb.is_password_encoded
                and password != ''
                and (password.startswith('««') is False or password.endswith('»»') is False)):
            password = password.replace('«', '').replace('»', '')
            write_icloud3_configuration_file()

        # Decode password if it is encoded and has the '««password»»' format
        if (password.startswith('««') or password.endswith('»»')):
            return base64_decode(password.replace('«', '').replace('»', ''))

    except Exception as err:
        # Corrupted, decode_all_passwords reports it
        pass

    return password

def base64_decode(string):
    """
    Decode the string via base64 decoder
    validate=True - A character that is not base64 is an error, not skipped
    utf-8         - See base64_encode, an ascii password decodes the same either way
    """
    # padding = 4 - (len(string) % 4)
    # string = string + ("=" * padding)
    # return base64.urlsafe_b64decode(string)

    base64_bytes = string.encode('ascii')
    string_bytes = base64.b64decode(base64_bytes, validate=True)
    return string_bytes.decode('utf-8')

#--------------------------------------------------------------------
def count_lines_of_code(start_directory, total_file_lines=0, total_code_lines=0, begin_start=None):

    if begin_start is None:
        log_info_msg(f"Lines Of Code Count - {start_directory}")
        log_info_msg(" ")
        log_info_msg("---All Lines---     ---Code Lines---   Module")
        log_info_msg("Total     Lines     Total     Lines")
        #           ("11111111  22222222  33333333  44444444

    for file_name in os.listdir(start_directory):
        file_name = os.path.join(start_directory, file_name)
        if file_io.file_exists(file_name):
            if file_name.endswith('.py') or file_name.endswith('.js'):
                with open(file_name, 'r') as f:
                    lines = f.readlines()
                    line_cnt = len(lines)
                    total_file_lines += line_cnt
                    code_cnt = 0
                    for line in lines:
                        if line is not None and len(line.strip()) > 3:
                            if (line.startswith("'")
                                    or line.startswith('#')):
                                continue

                        code_cnt += 1

                    total_code_lines += code_cnt

                    if begin_start is not None:
                        reldir_of_file_name = '.' + file_name.replace(begin_start, '')
                    else:
                        reldir_of_file_name = '.' + file_name.replace(start_directory, '')

                    log_info_msg(   f"{total_file_lines:<9} {line_cnt:<9} {total_code_lines:<9} "
                                    f"{code_cnt:<8} {reldir_of_file_name}")

    for file_name in os.listdir(start_directory):
        file_name = os.path.join(start_directory, file_name)
        if os.path.isdir(file_name):
            total_file_lines, total_code_lines = \
                count_lines_of_code(file_name, total_file_lines, total_code_lines, begin_start=start_directory)

    return total_file_lines, total_code_lines