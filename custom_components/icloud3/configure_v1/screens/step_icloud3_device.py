

from ...global_variables    import GlobalVariables as Gb
from ...const               import (DOMAIN,
                                    IPHONE, MAC, ICLOUD, WATCH, IPAD, AIRPODS,
                                    DEVICE_TYPE_NAME, DEVICE_TYPE_NAMES, DEVICE_TYPE_TRACKING_MODE,
                                    MOBAPP, NO_MOBAPP,
                                    TRACK, MONITOR, INACTIVE, OTHER,
                                    DEVICE_TRACKER, )
from ...const_config        import (CONF_APPLE_ACCT, CONF_DEVICES,
                                    CONF_DATA_SOURCE, CONF_TRACK_FROM_ZONES,
                                    CONF_TRACK_FROM_BASE_ZONE, CONF_LOG_ZONES, CONF_PICTURE,
                                    CONF_DEVICE_TYPE, CONF_INZONE_INTERVALS, CONF_RAW_MODEL,
                                    CONF_MODEL, CONF_MODEL_DISPLAY_NAME, CONF_AADEV_DEVICE_ID,
                                    CONF_LOG_LEVEL_DEVICES, CONF_IC3_DEVICENAME, CONF_FNAME,
                                    CONF_AADEV_NAME, CONF_MOBILE_APP_DEVICE, CONF_FMF_EMAIL,
                                    CONF_FMF_DEVICE_ID, CONF_TRACKING_MODE, CONF_INZONE_INTERVAL,
                                    CONF_FIXED_INTERVAL, CONF_AWAY_TIME_ZONE_1_OFFSET,
                                    CONF_AWAY_TIME_ZONE_1_DEVICES, CONF_AWAY_TIME_ZONE_2_OFFSET,
                                    CONF_AWAY_TIME_ZONE_2_DEVICES, CONF_EXCLUDED_SENSORS,
                                    DEFAULT_DEVICE_CONF, DEFAULT_GENERAL_CONF,
                                    CONF_PICTURE_WWW_DIRS, )
from ...const_char          import (AASEP, )

from ...utils.utils         import (instr, is_empty, isnot_empty, list_del, list_add, is_between,
                                    apple_user, apple_user_dev, apple_id_dev, )
from ...utils.messaging     import (_log, log_info_msg, log_exception, log_debug_msg,
                                    post_event, post_alert, post_greenbar_msg, update_alert_sensor,)

from ...startup             import config_file
from ...utils               import entity_io
from ...utils               import entity_reg_util as er_util

from .                      import form_icloud3_device as forms
from ..                     import selection_lists as lists
from ..                     import sensors_cf
from ..                     import utils_cf
from ..const_form_lists     import *


from homeassistant.util    import  slugify


DEVICE_NON_TRACKING_FIELDS =   [CONF_FNAME, CONF_PICTURE, CONF_DEVICE_TYPE, CONF_INZONE_INTERVAL,
                                CONF_FIXED_INTERVAL, CONF_LOG_ZONES,
                                CONF_AWAY_TIME_ZONE_1_OFFSET, CONF_AWAY_TIME_ZONE_1_DEVICES,
                                CONF_AWAY_TIME_ZONE_2_OFFSET, CONF_AWAY_TIME_ZONE_2_DEVICES]

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#           ICLOUD3 APPLE ACCOUNT CONFIG FLOW STEPS
#
#           - async_step_device_list
#           - form_import_apple_devices
#           - async_step_update_device
#           - async_step_update_other_device_parameters
#           - async_step_change_device_order
#           - async_step_picture_dir_filter
#           - async_step_review_inactive_devices
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>

class OptionsFlow_iCloud3Device_Steps:

    def initialize_icloud3_device_variables(self):
        '''
        Initialize the variables used by the iCloud3 Device screens. This is not an
        __init__ - the class is a mixin and only the flow handler's __init__ is run.
        It is called from the flow handler's initialize_options.
        '''
        self.conf_device                    = {}
        self.conf_device_idx                = 0
        self.update_device_ha_sensor_entity = {}       # Contains info regarding update_device and needed entity changes
        self.add_device_flag                = False
        self.is_deleting_device             = False    # Deleting device via config_flow, used in er_util.remove_dev_listener
        self.mobapp_scan_for_for_devicename = 'None'
        self.inactive_devices_key_text      = {}

        # Variables used for device selection and update on the device_list and device_update forms
        self.device_items_displayed         = []       # List of the devices displayed on the device_list form
        self.dev_page_last_selected_devicename = ['', ''] # Device's devicename last displayed on each page
        self.dev_page_no                    = 0        # device List form page number, starting with 0
        self.display_rarely_updated_parms   = False    # Display the fixed interval & track from zone parameters

        # Change Device Order fields
        self.cdo_devicenames                = {}
        self.cdo_new_order_idx              = {}
        self.cdo_curr_idx                   = 0

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#            DEVICE LIST
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    async def async_step_device_list(self, user_input=None, errors=None):
        '''
        Display the list of devices form and the function to be performed
        (add, update, delete) on the selected device.
        '''
        self.step_id = 'device_list'
        self.errors = errors or utils_cf.set_header_msg(self) or {}
        self.errors_user_input = {}
        self.add_device_flag = self.display_rarely_updated_parms = False
        await self.async_write_icloud3_configuration_file()

        if Gb.internet_error:
            self.errors['base'] = 'internet_error'

        if user_input is None:
            await lists.build_icloud_device_selection_list(self)
            await lists.build_mobapp_entity_selection_list(self)
            self.set_inactive_devices_header_msg()
            utils_cf.set_header_msg(self)
            lists.build_devices_list(self)
            self.update_device_ha_sensor_entity = {}

            return self.async_show_form(step_id='device_list',
                        data_schema=forms.form_device_list(self),
                        errors=self.errors,
                        last_step=False)


        user_input, action_item = utils_cf.action_text_to_item(self, user_input)
        utils_cf.log_step_info(self, user_input, action_item)

        if action_item == 'menu':
            self.update_device_ha_sensor_entity = {}
            return await self.async_step_menu()

        if instr(self.data_source, ICLOUD):
            if self._is_apple_acct_setup() is False:
                self.header_msg = 'apple_acct_not_set_up'

        device_cnt = len(Gb.conf_devices)

        #............................................................
        if (action_item in ['update_device', 'delete_device']
                and CONF_DEVICES not in user_input):
            action_item = ''

        if user_input.get('devices', '').startswith('➤ ADD'):
            action_item = 'add_device'
        elif user_input.get('devices', '').startswith('➤ IMPORT'):
            action_item = 'import_apple_devices'

        match action_item:
            case 'menu':
                self.dev_page_no = 0
                self.update_device_ha_sensor_entity = {}
                return await self.async_step_menu()

            case 'cancel_goto_previous':
                return await self.async_step_device_list()

            case 'add_device':
                self.update_device_ha_sensor_entity['add_device'] = True
                self.conf_device = DEFAULT_DEVICE_CONF.copy()
                self.add_device_flag = True
                return await self.async_step_update_device()
                return await self.async_step_add_device()

            case 'import_apple_devices':
                return await self.async_step_import_apple_devices()

            case 'review_inactive_devices':
                return await self.async_step_review_inactive_devices()

            case 'change_device_order':
                self.cdo_devicenames = [self._format_device_text_hdr(conf_device)
                                            for conf_device in Gb.conf_devices]
                self.cdo_new_order_idx = [x for x in range(0, len(Gb.conf_devices))]
                self.actions_list_default = 'move_down'
                return await self.async_step_change_device_order()

        #............................................................
        if user_input.get('devices', '').startswith('➤ OTHER DEVICES'):
            if action_item == 'delete_device':
                action_item = 'update_device'
            self.dev_page_no = 1 if self.dev_page_no == 0 else 0
            return await self.async_step_device_list()

        user_input = utils_cf.option_text_to_parm(user_input,
                                'devices', self.device_items_by_devicename)
        user_input[CONF_IC3_DEVICENAME] = user_input['devices']

        utils_cf.log_step_info(self, user_input, action_item)
        self._get_conf_device_selected(user_input)

        if action_item == 'update_device':
            return await self.async_open_update_device_screen(user_input[CONF_IC3_DEVICENAME])

        if action_item == 'delete_device':
            action_desc = ( f"Delete Device > {self.conf_device[CONF_FNAME]} "
                            f"({self.conf_device[CONF_IC3_DEVICENAME]})")
            self.confirm_action = {
                'action_desc': action_desc,
                'yes_func': self._delete_device,
                'return_to_func_async': self.async_step_device_list,
                'return_to_next_yes_func_async': self.async_step_device_list}

            return await self.async_step_confirm_action()

        await lists.build_icloud_device_selection_list(self)
        await lists.build_mobapp_entity_selection_list(self)
        self.set_inactive_devices_header_msg()
        utils_cf.set_header_msg(self)

        lists.build_devices_list(self)
        self.update_device_ha_sensor_entity = {}

        return self.async_show_form(step_id='device_list',
                        data_schema=forms.form_device_list(self),
                        errors=self.errors,
                        last_step=False)

#............................................................-
    def _get_conf_device_selected(self, user_input):
        '''
        Cycle through the devices listed on the device_list screen. If one was selected,
        get it's device name and position in the Gb.config_tracking[DEVICES] parameter.
        If Found, tThe position was saved in conf_device_idx
        Returns:
            - True = The devicename was found.
            - False = The devicename was not found.
        '''
        for idx, conf_device in enumerate(Gb.conf_devices):
            if conf_device[CONF_IC3_DEVICENAME] == user_input[CONF_IC3_DEVICENAME]:
                self.conf_device     = conf_device
                self.conf_device_idx = idx
                return True

        return False

#............................................................-
    async def async_open_update_device_screen(self, devicename):
        '''
        Display the Update Device screen for the devicename. This is the same as
        selecting the device on the iCloud3 Devices screen. It is also used by the
        HA Repairs flow (repairs.py) to open the device with a configuration error.

        Return:
            - The Update Device form
            - None = The devicename is not in the iCloud3 configuration
        '''
        if self._get_conf_device_selected({CONF_IC3_DEVICENAME: devicename}) is False:
            return None

        self.update_device_ha_sensor_entity['update_device'] = True
        return await self.async_step_update_device()

#-------------------------------------------------------------------------------------------
    def _delete_device(self):
        '''
        Delete the device_tracker entity and associated ic3 configuration
        '''

        try:
            devicename = self.conf_device[CONF_IC3_DEVICENAME]
            event_msg = (f"Configuration Changed > DeleteDevice-{devicename}, "
                        f"{self.conf_device[CONF_FNAME]}/"
                        f"{DEVICE_TYPE_NAME(self.conf_device[CONF_DEVICE_TYPE])}")
            post_event(event_msg)

            # if deleting last device, use _delete all to simplifying table resetting
            if len(Gb.conf_devices) <= 1:
                return self._delete_all_devices()

            sensors_cf.remove_device_tracker_and_sensor_entities(self, devicename)

            self.dev_page_last_selected_devicename[self.dev_page_no] = ''
            Gb.conf_devices.pop(self.conf_device_idx)
            self.update_config_file_tracking(force_config_update=True)

            if devicename in Gb.log_level_devices:
                list_del(Gb.log_level_devices, devicename)
                if is_empty(Gb.log_level_devices):
                    Gb.log_level_devices = [TRACK]
                self._update_config_file_general(user_input={CONF_LOG_LEVEL_DEVICES: Gb.log_level_devices})

            # The lists may have not been built if deleting a device when deleting an Apple acct
            if devicename in self.device_items_by_devicename:
                del self.device_items_by_devicename[devicename]

            if devicename in Gb.conf_device_sensors:
                del Gb.conf_device_sensors[devicename]

            # Remove any excluded sensors for this device from the conf_sensors and conf_device_sensors
            # excluded sensors list
            if instr(str(Gb.conf_device_sensors[CONF_EXCLUDED_SENSORS]), devicename):
                deleted_excluded_sensors = []
                for excluded_sensor in Gb.conf_device_sensors[CONF_EXCLUDED_SENSORS].copy():
                    _devicename, _sensor_base = er_util.get_devicename_sensor_base(excluded_sensor)
                    if devicename == _devicename:
                        list_del(Gb.conf_device_sensors[CONF_EXCLUDED_SENSORS], devicename)
                        list_add(deleted_excluded_sensors, excluded_sensor)

                if isnot_empty(deleted_excluded_sensors):
                    for excluded_sensor_text in Gb.conf_device_sensors[CONF_EXCLUDED_SENSORS].copy():
                        for deleted_excluded_sensor in deleted_excluded_sensors:
                            if instr(excluded_sensor_text, deleted_excluded_sensor):
                                list_del(Gb.conf_device_sensors[CONF_EXCLUDED_SENSORS], excluded_sensor_text)
                                break

        except Exception as err:
            log_exception(err)

#-------------------------------------------------------------------------------------------
    def _delete_all_devices(self):
        """
        Erase all ic3 devices,
        Delete the device_tracker entity and associated ic3 configuration
        """

        try:
            for conf_device in Gb.conf_devices:
                devicename = conf_device[CONF_IC3_DEVICENAME]
                sensors_cf.remove_device_tracker_and_sensor_entities(self, devicename)

            Gb.conf_devices = []
            self.device_items_by_devicename = {}       # List of the Devices in the Gb.conf_tracking[apple_accts] parameter
            self.device_items_displayed     = []       # List of the Devices displayed on the device_list form
            self.dev_page_last_selected_devicename = ['', ''] # Device's devicename last displayed on each page
            self.dev_page_no                = 0        # Device List form page number, starting with 0

            self.update_config_file_tracking(force_config_update=True)

        except Exception as err:
            log_exception(err)


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#            UPDATE DEVICE
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    async def async_step_update_device(self, user_input=None, errors=None):
        '''
        Display the device form. Validate and update the device parameters
        '''
        self.step_id = 'update_device'
        self.errors = errors or utils_cf.set_header_msg(self) or {}
        self.errors_user_input = {}
        self.errors_info_msg = {}
        self.multi_form_user_input = {}
        await self.async_write_icloud3_configuration_file()

        await lists.build_update_device_selection_lists(self, self.conf_device[CONF_IC3_DEVICENAME])

        if Gb.internet_error:
            self.errors['base'] = 'internet_error'

        if user_input is None or isnot_empty(self.errors):
            utils_cf.log_step_info(self, user_input)
            return self.async_show_form(step_id='update_device',
                                        data_schema=forms.form_update_device(self),
                                        errors=self.errors)

        if user_input.get(CONF_PICTURE, '').startswith('️️➤ SET PICTURE DIRECTORY FILTER'):
            self.multi_form_user_input = user_input
            self.multi_form_user_input[CONF_PICTURE]   = 'None'
            return await self.async_step_picture_dir_filter()

        user_input, action_item = utils_cf.action_text_to_item(self, user_input)
        utils_cf.log_step_info(self, user_input, action_item)

        user_input = utils_cf.strip_special_text_from_user_input(user_input, CONF_IC3_DEVICENAME)
        user_input = utils_cf.strip_special_text_from_user_input(user_input, CONF_FNAME)
        # user_input = utils_cf.strip_special_text_from_user_input(user_input, CONF_MOBILE_APP_DEVICE)

        if self.add_device_flag is False:
            self.dev_page_last_selected_devicename[self.dev_page_no] = self.conf_device[CONF_IC3_DEVICENAME]

        # exit_repair - Opened from HA Repairs, async_step_device_list ends the repair
        if (action_item in ['rtn_device_list', 'exit_repair']
                or user_input[CONF_IC3_DEVICENAME] == ''):
            return await self.async_step_device_list()
        elif action_item == 'menu':
            return await self.async_step_menu()

        utils_cf.log_step_info(self, user_input, action_item)

        user_input = utils_cf.option_text_to_parm(user_input,
                                'apple_devices_list_key', self.icloud_list_text_by_fname)
        user_input = utils_cf.option_text_to_parm(user_input,
                                CONF_MOBILE_APP_DEVICE, self.mobapp_list_text_by_entity_id)
        user_input = utils_cf.option_text_to_parm(user_input,
                                CONF_PICTURE, self.picture_by_filename)
        user_input = utils_cf.option_text_to_parm(user_input,
                                CONF_TRACKING_MODE, TRACKING_MODE_OPTIONS)
        utils_cf.log_step_info(self, user_input, action_item)

        self.errors = {}
        change_flag = False
        user_input  = self._validate_ic3_devicename(user_input)

        utils_cf.log_step_info(self, user_input, action_item)

        if (CONF_IC3_DEVICENAME not in self.errors
                and CONF_FNAME not in self.errors):
            user_input = self._resolve_selection_list_items(user_input)
            user_input = self._validate_data_source_selections(user_input)

            user_input = self._update_device_model_name_fields(user_input)
            change_flag = self._was_device_data_changed(user_input)

        if utils_cf.any_errors(self):
            self.errors['base'] = 'update_aborted'
            self.multi_form_user_input = user_input

            info_msg = self.errors_info_msg if self.errors_info_msg else None
            return self.async_show_form(step_id='update_device',
                            data_schema=forms.form_update_device(self),
                            errors=self.errors,
                            description_placeholders=info_msg)

        if self.add_device_flag:
            user_input = self._set_other_device_field_values(user_input)
            self._add_new_device_to_conf_devices(user_input)
            change_flag = True

        if change_flag is False:
            if action_item == 'update_other_device_parameters':
                return await self.async_step_update_other_device_parameters()

            return await self.async_step_device_list()

        # Device fname was changed --> change name on all of it's sensors
        if user_input[CONF_FNAME] != self.conf_device[CONF_FNAME]:
            self.update_device_ha_sensor_entity[CONF_FNAME] = user_input[CONF_FNAME]

        # Picture was changed to None, display Icon mdi: selector later on
        picture_changed_to_none = (user_input[CONF_PICTURE] == 'None' \
                                        and self.conf_device[CONF_PICTURE] != 'None')

        await self._update_gb_dicts_and_config_file(user_input)


        # Update the device_tracker & sensor entities now that the configuration has been updated
        if self.add_device_flag is False:
            self._update_changed_sensor_entities()

        if action_item == 'update_other_device_parameters':
            return await self.async_step_update_other_device_parameters()

        # Picture was changed to None, display Icon mdi: selector
        if picture_changed_to_none:
            return await self.async_step_update_device()

        return await self.async_step_device_list()

#-------------------------------------------------------------------------------------------
    async def _update_gb_dicts_and_config_file(self, user_input):
        '''
        Update the internal dicts and the configuration file with the new device config
        '''
        ui_devicename = user_input[CONF_IC3_DEVICENAME]

        only_non_tracked_field_updated = self._is_only_non_tracked_field_updated(user_input)
        self.conf_device.update(user_input)
        self.conf_device = config_file.sync_aadev_name_famshr_parameter(self.conf_device)
        Gb.conf_devices[self.conf_device_idx] = self.conf_device
        Gb.name_x_devicename[ui_devicename]   = self.conf_device[CONF_FNAME]
        Gb.name_x_devicename[self.conf_device[CONF_FNAME]] = ui_devicename

        # Update the configuration file
        add_change_msg = 'Add' if self.add_device_flag else 'Change'
        post_event( f"Configuration Changed > {add_change_msg}Device-{ui_devicename}, "
                    f"{self.conf_device[CONF_FNAME]}/"
                    f"{DEVICE_TYPE_NAME(self.conf_device[CONF_DEVICE_TYPE])}")

        self.dev_page_last_selected_devicename[self.dev_page_no] = ui_devicename
        self.update_config_file_tracking(force_config_update=True)

        # Rebuild this list in case anything changed
        Gb.devicenames_by_aadev_name = {}
        Gb.aadev_names_by_devicename = {}
        for conf_device in Gb.conf_devices:
            devicename    = conf_device.get(CONF_IC3_DEVICENAME)
            aadevice_dname = conf_device.get(CONF_AADEV_NAME)
            Gb.devicenames_by_aadev_name[aadevice_dname] = devicename
            Gb.aadev_names_by_devicename[devicename]     = aadevice_dname
            #Gb.Devices_by_icloud_device_id[device_id]    =

        await lists.build_icloud_device_selection_list(self)

        self.header_msg = 'conf_updated'
        if only_non_tracked_field_updated:
            list_add(self.config_parms_update_control, ['devices', ui_devicename])
        else:
            list_add(self.config_parms_update_control, ['tracking', 'restart'])

#.....................................................
    def _add_new_device_to_conf_devices(self, user_input):
        self.create_device_tracker_sensor_enities_on_exit = True
        self.conf_device.update(user_input)
        self.conf_device = config_file.sync_aadev_name_famshr_parameter(self.conf_device)
        Gb.conf_devices.append(self.conf_device)

        # Add the new device to the device_list form and and set it's position index
        self.conf_device_idx = len(Gb.conf_devices) - 1
        self.dev_page_no     = 1 if self.dev_page_no == 0 else 0
        ui_devicename        = user_input[CONF_IC3_DEVICENAME]
        self.device_items_by_devicename[ui_devicename] = \
                    lists.format_device_list_item(self, self.conf_device)

#.....................................................
    def _set_other_device_field_values(self, user_input):
        '''
        Set the device type and inZone interval fields
        '''

        # Get device_type from iCloud device info
        device_type = ''
        if user_input[CONF_AADEV_NAME] != 'None':
            aadev_name  = user_input[CONF_AADEV_NAME]
            apple_id    = user_input.get(CONF_APPLE_ACCT, '')
            if apple_id in Gb.AppleAcct_by_apple_id:
                AppleAcct = Gb.AppleAcct_by_apple_id[apple_id]
                device_id = AppleAcct.device_id_by_aadev_dname.get(aadev_name, '')
                AADev = AppleAcct.AADev_by_device_id.get(device_id)
                if AADev and AADev.device_type in DEVICE_TYPE_NAMES:
                    device_type = AADev.device_type

        # Get device_type from mobapp info
        if (device_type == ''
                and user_input[CONF_MOBILE_APP_DEVICE] != 'None'):
            mobapp_dname = user_input[CONF_MOBILE_APP_DEVICE]
            if mobapp_dname in Gb.device_info_by_mobapp_dname:
                _device_type = Gb.device_info_by_mobapp_dname[mobapp_dname][2].lower() # ipad6,3 --> ipad
                for dev_type in DEVICE_TYPE_NAMES:
                    if _device_type.startswith(dev_type):
                        device_type = dev_type
                        break

        # Get device_type from ic3_devicename
        if device_type == '':
            ic3_devicename = user_input[CONF_IC3_DEVICENAME].lower()
            ic3_fname = user_input[CONF_FNAME].lower()
            for dev_type in DEVICE_TYPE_NAMES:
                if dev_type == MAC:
                    continue
                if instr(ic3_devicename, dev_type) or instr(ic3_fname, dev_type):
                    device_type = dev_type
                    break

        if device_type == '':
            device_type = IPHONE

        user_input[CONF_DEVICE_TYPE]       = device_type
        # Use the device type's tracking mode only if the form's default (Track) was not changed
        if user_input[CONF_TRACKING_MODE] == DEFAULT_DEVICE_CONF[CONF_TRACKING_MODE]:
            user_input[CONF_TRACKING_MODE] = DEVICE_TYPE_TRACKING_MODE(device_type)

        inzone_interval_item =  NO_MOBAPP if user_input[CONF_MOBILE_APP_DEVICE] == 'None' else \
                                OTHER     if user_input[CONF_TRACKING_MODE] == MONITOR else \
                                device_type
        user_input[CONF_INZONE_INTERVAL] = \
                Gb.conf_general[CONF_INZONE_INTERVALS].get(inzone_interval_item, 120)



        return user_input

#-------------------------------------------------------------------------------------------
    def _resolve_selection_list_items(self, user_input):
        '''
        Extract the apple_acct and icloud_dname (CONF_AADEV_NAME) from the
        user_input icloud_dname-AASEP-apple_acct value

        Note: The value in self.icloud_list_text_by_fname ends with a '.' when the item
        is in an apple acts list but without the '.' whe it has been selected and is 'this' device
        This Device:
            'Gary-AirPods Pro⟢gcobb321@gmail.com': 'Gary-AirPods Pro⟢GaryCobb, AirPods Pro 2nd gen'
        To be selected (in an accts list):
            'Gary-AirPods Pro⟢gcobb321@gmail.com': 'Gary-AirPods Pro⟢GaryCobb, AirPods Pro 2nd gen.'

        From: 'famshr_devicename': 'Gary-AirPods Pro⟢GaryCobb, AirPods Pro 2nd gen.'
        To:   'apple_account': 'gcobb321@gmail.com', 'famshr_devicename': 'Gary-AirPods Pro',
        '''

        # Get the dname_apple_acct key from the value description of FAMSHR_DEVICENAME field
        if user_input['apple_devices_list_key']  == 'nodev':
            user_input['apple_devices_list_key']  = 'None'
        if user_input[CONF_MOBILE_APP_DEVICE] == 'nodev':
            user_input[CONF_MOBILE_APP_DEVICE] = 'None'

        # apple_id_aadev_name = [_apple_id_aadev_name
        #                     for _apple_id_aadev_name, v in self.icloud_list_text_by_fname.items()
        #                     if (v == user_input[CONF_AADEV_NAME])]

        apple_devices_list_key = user_input['apple_devices_list_key']

        if (apple_devices_list_key.startswith('.')
                or apple_devices_list_key.startswith('ⓧ')):
            user_input[CONF_APPLE_ACCT]  = self.conf_device[CONF_APPLE_ACCT]
            user_input[CONF_AADEV_NAME]  = self.conf_device[CONF_AADEV_NAME]
            self.errors[CONF_AADEV_NAME] = 'invalid_selection'

        elif apple_devices_list_key == 'None':
            user_input[CONF_APPLE_ACCT]         = ''
            user_input[CONF_AADEV_NAME]         = 'None'
            user_input[CONF_AADEV_DEVICE_ID]    = ''
            user_input[CONF_RAW_MODEL]          = ''
            user_input[CONF_MODEL]              = ''
            user_input[CONF_MODEL_DISPLAY_NAME] = ''

        elif instr(apple_devices_list_key, AASEP):
            # apple_devices_key = aadev_name{AASEP}apple_id
            _aadev_name, _apple_id         = apple_devices_list_key.split(AASEP)
            user_input[CONF_APPLE_ACCT]    = _apple_id
            user_input[CONF_AADEV_NAME]    = _aadev_name
        else:
            user_input[CONF_APPLE_ACCT]    = self.conf_device[CONF_APPLE_ACCT]
            user_input[CONF_AADEV_NAME]    = self.conf_device[CONF_AADEV_NAME]

        if CONF_FMF_EMAIL in user_input:
            user_input[CONF_FMF_EMAIL]     = 'None'
            user_input[CONF_FMF_DEVICE_ID] = ''

        # Check the MobApp for an invalid selection
        if (user_input[CONF_MOBILE_APP_DEVICE].startswith('.')
                or user_input[CONF_MOBILE_APP_DEVICE].startswith('ⓧ')):
            user_input[CONF_MOBILE_APP_DEVICE] = self.conf_device[CONF_MOBILE_APP_DEVICE]
            self.errors[CONF_MOBILE_APP_DEVICE] = 'invalid_selection'

        # Check the MobApp for an invalid selection
        if user_input[CONF_PICTURE].startswith('.'):
            user_input[CONF_PICTURE]  = self.conf_device[CONF_PICTURE]
            self.errors[CONF_PICTURE] = 'invalid_selection'

        if (user_input[CONF_AADEV_NAME] == 'None'
                and user_input[CONF_MOBILE_APP_DEVICE] == 'None'
                and user_input[CONF_TRACKING_MODE] != INACTIVE):
            self.errors[CONF_AADEV_NAME]    = 'no_data_source'
            self.errors[CONF_TRACKING_MODE] = 'no_data_source_set_inactive'

        return user_input

#-------------------------------------------------------------------------------------------
    def _is_only_non_tracked_field_updated(self, user_input):
        '''
        Cycle through the fields in the working fields dictionary for the device and see if
        only non-tracked fields were updated.

        Update the device's fields if only non-tracked fields were updated
        Restart iCloud3 if a tracked field was updated
        '''

        try:
            if Gb.conf_devices == []:
                return False

            for pname, pvalue in user_input.items():
                if (Gb.conf_devices[self.conf_device_idx][pname] != pvalue
                        and pname not in DEVICE_NON_TRACKING_FIELDS):
                    return False
        except:
            return False

        return True

#-------------------------------------------------------------------------------------------
    def _validate_ic3_devicename(self, user_input):
        '''
        Validate the updated device parameters
        '''

        ui_devicename  = user_input[CONF_IC3_DEVICENAME] = slugify(user_input[CONF_IC3_DEVICENAME]).strip()
        ui_fname       = user_input[CONF_FNAME]          = user_input[CONF_FNAME].strip()

        if ui_devicename == '':
            self.errors[CONF_IC3_DEVICENAME] = 'required_field'
            return user_input

        if ui_fname == '':
            self.errors[CONF_FNAME] = 'required_field'
            return user_input

        # Can not change the devicename or fname if the device is disabled in HA. The HA
        # device registry item is the only record of it being disabled. Renaming the
        # device removes it and the renamed device would be enabled.
        if (self.add_device_flag is False
                and self.conf_device[CONF_IC3_DEVICENAME] in Gb.ha_disabled_by_by_devicename):
            if ui_devicename != self.conf_device[CONF_IC3_DEVICENAME]:
                self.errors[CONF_IC3_DEVICENAME] = 'ha_disabled_no_rename'
            if ui_fname != self.conf_device[CONF_FNAME]:
                self.errors[CONF_FNAME] = 'ha_disabled_no_rename'
            if CONF_IC3_DEVICENAME in self.errors or CONF_FNAME in self.errors:
                return user_input

        err_devicename = err_fname = ''
        if ui_devicename != self.conf_device[CONF_IC3_DEVICENAME]:
            err_devicename = self.is_devicename_used(ui_devicename)
        if ui_fname != self.conf_device[CONF_FNAME]:
            err_fname = self.is_fname_used(ui_devicename, ui_fname)

        if err_devicename == 'icloud3':
            self.errors[CONF_IC3_DEVICENAME] = 'used_by_other_ic3_device'
            self.errors_info_msg['info_msg'] = ''

        elif err_devicename != '':
            self.errors[CONF_IC3_DEVICENAME] = 'used_by_other_integration'
            self.errors_info_msg['info_msg'] = f"({err_devicename})"

        # Do not check fname if the devicename is invalid
        if err_fname != '' and CONF_IC3_DEVICENAME not in self.errors:
            self.errors[CONF_FNAME] = 'used_by_other_ic3_device'
            self.errors_info_msg['info_msg'] = f"({err_fname})"

        # Can not change tracking mode if device is disabled in HA
        if (user_input[CONF_TRACKING_MODE] != self.conf_device[CONF_TRACKING_MODE]
                and user_input[CONF_TRACKING_MODE] != INACTIVE
                and ui_devicename in Gb.ha_disabled_by_by_devicename):
            user_input[CONF_TRACKING_MODE] = self.conf_device[CONF_TRACKING_MODE]

        return user_input

#-------------------------------------------------------------------------------------------
    def is_devicename_used(self, devicename):

        # Is devicename used by another iCloud3 device
        if devicename in self.device_items_by_devicename:
            return 'icloud3'

        # Is devicename used by another ha device_tracker entity
        device_tracker_entities, device_tracker_entity_data = \
                        entity_io.get_entity_registry_data(domain=DEVICE_TRACKER)
        dt_devicename = f"{DEVICE_TRACKER}.{devicename}"

        if (dt_devicename in device_tracker_entities
                and device_tracker_entity_data[dt_devicename]['platform'] != DOMAIN):
            return device_tracker_entity_data[dt_devicename]['platform']

        return ''

#-------------------------------------------------------------------------------------------
    def is_fname_used(self, devicename, fname):

        # Is fname used by another iCloud3 device
        used_by_devicename = [conf_device[CONF_IC3_DEVICENAME]
                                for conf_device in Gb.conf_devices
                                if (conf_device[CONF_IC3_DEVICENAME] != devicename
                                    and conf_device[CONF_FNAME] == fname)]

        if isnot_empty(used_by_devicename):
            return used_by_devicename[0]

        return ''

#-------------------------------------------------------------------------------------------
    def _validate_data_source_selections(self, user_input):
        '''
        Check the devicenames in device's configuration for any errors in the iCloud and
        Mobile App fields.

        Parameters:
            - user_input - the conf_device or user_input item for the device

        Return:
            - self.errors[xxx] will be set if any errors are found
            - user_input
        '''
        ui_apple_id         = user_input[CONF_APPLE_ACCT]
        ui_aadev_name       = user_input[CONF_AADEV_NAME]
        ui_mobile_app_name  = user_input[CONF_MOBILE_APP_DEVICE]
        apple_id_aadev_name = apple_id_dev(ui_apple_id, ui_aadev_name)

        if ui_aadev_name.strip() == '':
            user_input[CONF_AADEV_NAME] = 'None'
            user_input[CONF_APPLE_ACCT] = ''

        if user_input[CONF_AADEV_NAME].strip() == '':
                    user_input[CONF_AADEV_NAME] = 'None'
                    user_input[CONF_APPLE_ACCT]     = ''

        if (user_input[CONF_MOBILE_APP_DEVICE].strip() == ''
                or user_input[CONF_MOBILE_APP_DEVICE] == 'scan_hdr'):
            user_input[CONF_MOBILE_APP_DEVICE] = 'None'

        if (ui_apple_id  == ''
                and ui_aadev_name != 'None'):
            self.errors[CONF_AADEV_NAME] = 'unknown_apple_acct'

        elif (ui_aadev_name != 'None'
                and apple_id_aadev_name not in self.icloud_list_text_by_fname
                and instr(Gb.conf_tracking[CONF_DATA_SOURCE], ICLOUD)):
            self.errors[CONF_AADEV_NAME] = 'unknown_icloud'

        elif (ui_aadev_name == 'None'
                and ui_mobile_app_name == 'None'
                and self.add_device_flag is False
                and user_input.get(CONF_TRACKING_MODE, TRACK) != INACTIVE):
            self.errors[CONF_AADEV_NAME]    = 'no_data_source'
            self.errors[CONF_TRACKING_MODE] = 'no_data_source_set_inactive'

        if (ui_mobile_app_name != 'None'
                and ui_mobile_app_name not in self.mobapp_list_text_by_entity_id
                and instr(Gb.conf_tracking[CONF_DATA_SOURCE], MOBAPP)):
            self.errors[CONF_MOBILE_APP_DEVICE] = 'unknown_mobapp'

        # Not an error, the device can be saved (utils_cf.NOTICE_ERROR_MSG). It tells the
        # user the MobApp device is disabled in HA.
        elif ui_mobile_app_name in Gb.mobapp_id_by_disabled_mobapp_dname:
            self.errors[CONF_MOBILE_APP_DEVICE] = 'mobapp_disabled_in_ha'

        # A Monitored device uses the data refreshed by a Tracked device in the same Apple
        # Acct. It can not be the last Tracked device or be in an Apple Acct with no Tracked
        # devices. Reset it to Tracked and do not save the update. Inactive is ok.
        # Not done when the form is displayed (user_input is the conf_device), only on an update.
        if (user_input is not self.conf_device
                and user_input.get(CONF_TRACKING_MODE) == MONITOR
                and user_input[CONF_APPLE_ACCT] != ''
                and user_input[CONF_AADEV_NAME] != 'None'
                and CONF_AADEV_NAME not in self.errors):
            devicename = self.conf_device.get(CONF_IC3_DEVICENAME)
            other_tracked_devices = [conf_device
                            for conf_device in Gb.conf_devices
                            if (conf_device.get(CONF_IC3_DEVICENAME) != devicename
                                and conf_device.get(CONF_APPLE_ACCT) == user_input[CONF_APPLE_ACCT]
                                and conf_device.get(CONF_TRACKING_MODE) == TRACK)]
            if other_tracked_devices == []:
                self.errors[CONF_TRACKING_MODE]           = 'monitored_device_needs_tracked'
                self.errors_user_input[CONF_TRACKING_MODE] = TRACK
                user_input[CONF_TRACKING_MODE]            = TRACK

        return user_input

#-------------------------------------------------------------------------------------------
    def _update_device_model_name_fields(self, user_input):
        '''
        Adds the device model info fields to the user_input so they will be update
        if anything changed
        '''

        ui_apple_id     = user_input[CONF_APPLE_ACCT]
        ui_aadev_name = user_input[CONF_AADEV_NAME]
        AppleAcct = Gb.AppleAcct_by_apple_id.get(ui_apple_id)
        if AppleAcct:
            device_id = AppleAcct.device_id_by_aadev_dname.get(ui_aadev_name)
            if device_id:
                AADev = AppleAcct.AADev_by_device_id.get(device_id)
                if AADev:
                    user_input[CONF_AADEV_DEVICE_ID]    = device_id
                    user_input[CONF_AADEV_NAME]         = AADev.name
                    user_input[CONF_RAW_MODEL]          = AADev.raw_model
                    user_input[CONF_MODEL]              = AADev.model
                    user_input[CONF_MODEL_DISPLAY_NAME] = AADev.model_display_name

        return user_input

#-------------------------------------------------------------------------------------------
    def _was_device_data_changed(self, user_input):
        """ Cycle thru old and new data and identify changed fields

            Returns:
                True if anything was changed
            Updates:
                sensor_entity_attrs_changed based on changes detected
        """

        if utils_cf.any_errors(self):
            return False

        change_flag = False
        if CONF_IC3_DEVICENAME in user_input:
            self.update_device_ha_sensor_entity[CONF_IC3_DEVICENAME]  = self.conf_device[CONF_IC3_DEVICENAME]
            self.update_device_ha_sensor_entity['new_ic3_devicename'] = user_input[CONF_IC3_DEVICENAME]
        if CONF_TRACKING_MODE in user_input:
            self.update_device_ha_sensor_entity[CONF_TRACKING_MODE]   = self.conf_device[CONF_TRACKING_MODE]
            self.update_device_ha_sensor_entity['new_tracking_mode']  = user_input[CONF_TRACKING_MODE]

        for pname, pvalue in self.conf_device.items():
            if pname not in user_input:
                continue

            if user_input[pname] != pvalue:
                change_flag = True

        return change_flag

#-------------------------------------------------------------------------------------------
    def _update_changed_sensor_entities(self):
        """ Update the device_tracker sensors if needed"""

        # Use the current ic3_devicename since that is how the Device & DeviceTracker objects with the
        # device_tracker and sensor entities are stored. If the devicename was also changed, the
        # device_tracker and sensor entity names will be changed later

        devicename        = self.update_device_ha_sensor_entity[CONF_IC3_DEVICENAME]
        new_devicename    = self.update_device_ha_sensor_entity['new_ic3_devicename']
        tracking_mode     = self.update_device_ha_sensor_entity[CONF_TRACKING_MODE]
        new_tracking_mode = self.update_device_ha_sensor_entity['new_tracking_mode']

        # fname was changed - change the fname of device_tracker and all sensors to the new fname
        # Inactive devices were not created so they are not in Gb.DeviceTrackers_by_devicename
        if (devicename == new_devicename
                and CONF_FNAME in self.update_device_ha_sensor_entity
                and Gb.DeviceTrackers_by_devicename.get(devicename)):
            DeviceTracker = Gb.DeviceTrackers_by_devicename[devicename]
            DeviceTracker.update_entity_attribute(new_fname=self.conf_device[CONF_FNAME])

            for sensor, Sensor in Gb.Sensors_by_devicename[devicename].items():
                try:
                    Sensor.update_entity_attribute(new_fname=self.conf_device[CONF_FNAME])
                except  Exception as err:
                    # log_exception(err)
                    pass

        # devicename was changed - delete device_tracker and all sensors for
        # devicename and add them for new_devicename
        if devicename != new_devicename:
            self.update_config_file_tracking(force_config_update=True)
            self.create_device_tracker_sensor_enities_on_exit = True

            sensors_cf.remove_device_tracker_and_sensor_entities(self, devicename)

        # If the device was 'inactive' it's entity may not exist since they are not created for
        # inactive devices. If so, create it now if it is no longer 'inactive'.
        elif (tracking_mode == INACTIVE
                and new_tracking_mode != INACTIVE
                and Gb.DeviceTrackers_by_devicename.get(new_devicename) is None):
            # Enable the device so it won't be reset to Inactive on a restart
            self.create_device_tracker_sensor_enities_on_exit = True

        # If the device is now 'inactive' it's entity exists, delete it
        elif (new_tracking_mode == INACTIVE
                and tracking_mode != INACTIVE
                and Gb.DeviceTrackers_by_devicename.get(new_devicename)):
            sensors_cf.remove_device_tracker_and_sensor_entities(self, devicename)

        # If the device was 'monitored' and is now tracked, create the tracked sensors
        elif (tracking_mode == MONITOR
                and new_tracking_mode == TRACK):
            sensors_list = sensors_cf.build_all_sensors_list()
            self.create_device_tracker_sensor_enities_on_exit = True

        # Any tracking mode change adds or removes the device on the dashboard views and
        # the fname is the card name on those views
        if (tracking_mode != new_tracking_mode
                or CONF_FNAME in self.update_device_ha_sensor_entity):
            self.rebuild_ic3db_dashboards = True

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#            UPDATE OTHER DEVICE PARAMETERS
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    async def async_step_update_other_device_parameters(self, user_input=None, errors=None):
        self.step_id = 'update_other_device_parameters'
        user_input, action_item = utils_cf.action_text_to_item(self, user_input)

        if user_input is None:
            return self.async_show_form(step_id='update_other_device_parameters',
                                        data_schema=forms.form_update_other_device_parameters(self),
                                        errors=self.errors)

        utils_cf.log_step_info(self, user_input, action_item)

        if action_item == 'rtn_update_device':
                return await self.async_step_update_device()

        user_input = utils_cf.strip_special_text_from_user_input(user_input, CONF_FNAME)
        user_input = utils_cf.option_text_to_parm(user_input,
                                CONF_DEVICE_TYPE, DEVICE_TYPE_NAMES)
        user_input = utils_cf.option_text_to_parm(user_input,
                                CONF_TRACK_FROM_BASE_ZONE, self.zone_name_key_text)

        user_input  = self._finalize_other_parameters_selections(user_input)
        change_flag = self.add_device_flag or self._was_device_data_changed(user_input)
        devicename  = self.conf_device[CONF_IC3_DEVICENAME]

        # Device fname was changed --> change name on all of it's sensors
        if user_input[CONF_FNAME] == '':
            user_input[CONF_FNAME] = self.conf_device[CONF_FNAME]
        if user_input[CONF_FNAME] != self.conf_device[CONF_FNAME]:
            self.update_device_ha_sensor_entity[CONF_FNAME] = user_input[CONF_FNAME]
            list_add(self.config_parms_update_control, ['tracking', 'restart'])

        if utils_cf.any_errors(self):
            self.errors['base'] = 'update_aborted'
            return self.async_show_form(step_id='update_other_device_parameters',
                            data_schema=forms.form_update_other_device_parameters(self),
                            errors=self.errors)

        elif change_flag and action_item == 'save':
            list_add(self.config_parms_update_control, ['devices', devicename])
            tfz_changed = (user_input[CONF_TRACK_FROM_ZONES] != self.conf_device[CONF_TRACK_FROM_ZONES])
            self.conf_device.update(user_input)
            self.header_msg = 'conf_updated'

            if tfz_changed:
                sensors_cf.update_track_from_zones_sensors(self, user_input)

        if self.add_device_flag:
            self.header_msg = 'conf_updated'
            return await self.async_step_device_list(errors)
            # errors = {'base': 'conf_updated'}
            # return await self.async_step_device_list(errors)

        return await self.async_step_update_device()

#-------------------------------------------------------------------------------------------
    def _finalize_other_parameters_selections(self, user_input):
        '''
        Check the devicenames in device's configuration for any errors in the iCloud and
        Mobile App fields.

        Parameters:
            - user_input - the conf_device or user_input item for the device

        Return:
            - self.errors[xxx] will be set if any errors are found
            - user_input
        '''
        # Build 'log_zones' list
        if ('none' in user_input[CONF_LOG_ZONES]
                and 'none' not in self.conf_device[CONF_LOG_ZONES]):
            log_zones = []
        else:
            log_zones = [zone   for zone in self.zone_name_key_text.keys()
                                if zone in user_input[CONF_LOG_ZONES] and zone != '.' ]
        if log_zones == []:
            log_zones = ['none']
        else:
            user_input[CONF_LOG_ZONES].append('name-zone')
            log_zones.append([item  for item in user_input[CONF_LOG_ZONES]
                                    if item.startswith('name')][0])
        user_input[CONF_LOG_ZONES] = log_zones

        # See if there are any track_from_zone changes that will be processed after the
        # device is updated
        new_tfz_zones_list, remove_tfz_zones_list = \
                    sensors_cf.devices_form_identify_new_and_removed_tfz_zones(self, user_input)

        self.update_device_ha_sensor_entity['new_tfz_zones']    = new_tfz_zones_list
        self.update_device_ha_sensor_entity['remove_tfz_zones'] = remove_tfz_zones_list

        # Build 'track_from_zones' list
        track_from_zones = [zone    for zone in self.zone_name_key_text.keys()
                                    if (zone in user_input[CONF_TRACK_FROM_ZONES]
                                        and zone not in ['.',
                                            self.conf_device[CONF_TRACK_FROM_BASE_ZONE]])]

        track_from_zones.append(self.conf_device[CONF_TRACK_FROM_BASE_ZONE])
        list_add(track_from_zones, user_input[CONF_TRACK_FROM_BASE_ZONE])
        user_input[CONF_TRACK_FROM_ZONES] = track_from_zones

        # NumberSelector always returns a float, the intervals are integer minutes
        user_input[CONF_INZONE_INTERVAL] = int(user_input[CONF_INZONE_INTERVAL])
        user_input[CONF_FIXED_INTERVAL]  = int(user_input[CONF_FIXED_INTERVAL])

        if is_between(user_input[CONF_FIXED_INTERVAL], 1, 2):
            user_input[CONF_FIXED_INTERVAL] = 3
            self.errors[CONF_FIXED_INTERVAL] = 'fixed_interval_invalid_range'

        return user_input


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#           CHANGE DEVICE ORDER
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    async def async_step_change_device_order(self, user_input=None, errors=None):
        self.step_id = 'change_device_order'
        user_input, action_item = utils_cf.action_text_to_item(self, user_input)

        if user_input is None:
            utils_cf.log_step_info(self, user_input, action_item)
            self.cdo_devicenames = [self._format_device_text_hdr(conf_device)
                                        for conf_device in Gb.conf_devices]
            self.cdo_new_order_idx = [x for x in range(0, len(Gb.conf_devices))]
            self.actions_list_default = 'move_down'
            return self.async_show_form(step_id='change_device_order',
                                        data_schema=forms.form_change_device_order(self),
                                        errors=self.errors)

        if action_item == 'rtn_device_list':
            return await self.async_step_device_list()

        if action_item == 'save':
            new_conf_devices = []
            for idx in self.cdo_new_order_idx:
                new_conf_devices.append(Gb.conf_devices[idx])

            Gb.conf_devices = new_conf_devices
            config_file.set_conf_devices_index_by_devicename()
            self.update_config_file_tracking(force_config_update=True)
            lists.build_devices_list(self)
            list_add(self.config_parms_update_control, ['restart', 'profile'])

            self.header_msg = 'conf_updated'
            return await self.async_step_device_list(errors)
            # errors = {'base': 'conf_updated'}
            # return await self.async_step_device_list(errors)

        self.cdo_curr_idx = self.cdo_devicenames.index(user_input['device_desc'])
        new_idx = self.cdo_curr_idx

        if action_item == 'move_up':
            if new_idx > 0:
                new_idx = new_idx - 1

        elif action_item == 'move_down':
            if new_idx < len(self.cdo_devicenames) - 1:
                new_idx = new_idx + 1
        self.actions_list_default = action_item

        if new_idx != self.cdo_curr_idx:
            self.cdo_devicenames[self.cdo_curr_idx], self.cdo_devicenames[new_idx] = \
                    self.cdo_devicenames[new_idx], self.cdo_devicenames[self.cdo_curr_idx]
            self.cdo_new_order_idx[self.cdo_curr_idx], self.cdo_new_order_idx[new_idx] = \
                    self.cdo_new_order_idx[new_idx], self.cdo_new_order_idx[self.cdo_curr_idx]

            self.cdo_curr_idx = new_idx

        return self.async_show_form(step_id='change_device_order',
                            data_schema=forms.form_change_device_order(self),
                            errors=self.errors)


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#              PICTURE DIRECTORY FILTER
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    async def async_step_picture_dir_filter(self, user_input=None, errors=None):
        self.step_id = 'picture_dir_filter'
        user_input, action_item = utils_cf.action_text_to_item(self, user_input)
        utils_cf.log_step_info(self, user_input, action_item)

        if action_item == 'goto_previous':
            return await self.async_step_update_device()

        await lists.build_www_directory_filter_list(self)

        if action_item == 'save':
            Gb.picture_www_dirs = []
            for group_no in ['1', '2', '3', '4', '5']:
                ui_group_name = f"www_group_{group_no}"
                if ui_group_name in user_input:
                    for dir in user_input[ui_group_name]:
                        list_add(Gb.picture_www_dirs, dir)

            Gb.conf_profile[CONF_PICTURE_WWW_DIRS] = Gb.picture_www_dirs
            self.picture_by_filename = {}
            await lists.build_picture_filename_selection_list(self)
            self._update_config_file_general(user_input)
            return await self.async_step_update_device()

        return self.async_show_form(step_id='picture_dir_filter',
                            data_schema=forms.form_picture_dir_filter(self),
                            errors=self.errors)


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#            REVIEW INACTIVE DEVICES
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    async def async_step_review_inactive_devices(self, user_input=None, errors=None):
        '''
        There are inactive devices. Display the list of devices and confirm they should
        remain active.
        ACTION_LIST_OPTIONS['update_tracking_mode'],
        '''

        self.step_id = 'review_inactive_devices'
        self.errors = errors or {}
        self.errors_user_input = {}

        user_input, action_item = utils_cf.action_text_to_item(self, user_input)
        utils_cf.log_step_info(self, user_input, action_item)

        if user_input is None and action_item is None:
            return self.async_show_form(step_id='review_inactive_devices',
                        data_schema=forms.form_review_inactive_devices(self),
                        errors=self.errors,
                        last_step=False)

        # if user_input['inactive_devices'] != ['none']:
        #     action_item = 'update_tracking_mode'

        if action_item == 'menu':
            return await self.async_step_menu()

        if action_item == 'update_tracking_mode':
            self._update_tracking_mode(user_input)

            action_item = 'exit' if self.menu_item == 'exit' else 'rtn_device_list'

        if action_item == 'rtn_device_list':
            return await self.async_step_device_list()

        if action_item == 'exit':
            # This is in config_flow.py
            return await self.exit_configure_settings_final_tasks()

        return self.async_show_form(step_id='review_inactive_devices',
                        data_schema=forms.form_review_inactive_devices(self),
                        errors=self.errors,
                        last_step=False)

#-------------------------------------------------------------------------------------------
    def _update_tracking_mode(self, user_input):

        devicename_list = user_input['inactive_devices']

        for conf_device in Gb.conf_devices:
            devicename = conf_device[CONF_IC3_DEVICENAME]
            if 'all' in devicename_list or devicename in devicename_list:
                if conf_device[CONF_DEVICE_TYPE] in [IPHONE, WATCH]:
                    conf_device[CONF_TRACKING_MODE] = TRACK
                elif conf_device[CONF_DEVICE_TYPE] in [IPAD, MAC]:
                    conf_device[CONF_TRACKING_MODE] = MONITOR

            if Gb.DeviceTrackers_by_devicename.get(devicename) is None:
                self.create_device_tracker_sensor_enities_on_exit = True

        self.header_msg = 'action_completed'
        list_add(self.config_parms_update_control, 'restart')
        self.update_config_file_tracking(force_config_update=True)

#-------------------------------------------------------------------------------------------
    # UNUSED (10/31/2026) - not called anywhere. Commented out, delete after v3.8.0
    # def _check_inactive_devices(self):

    #     inactive_list = [conf_device[CONF_IC3_DEVICENAME]
    #                         for conf_device in Gb.conf_devices
    #                         if conf_device[CONF_TRACKING_MODE] == INACTIVE]

    #     return inactive_list != [] or self.inactive_devices_key_text.get('keep_inactive', False)

#-------------------------------------------------------------------------------------------
    def set_inactive_devices_header_msg(self):
        '''
        Display the All/Most/Some Devices are Inactive message by setting the header message key.

        Return none, few, some, most, all based on the number of inactive devices
        '''

        self.header_msg     = ''
        if self.menu_item == 'exit_no_inactive_check':
            return ''

        device_cnt, inactive_device_cnt, inactive_pct = config_file.device_cnts()

        if (instr(self.data_source, ICLOUD)
                and self._is_apple_acct_setup() is False):
            self.header_msg = 'apple_acct_not_set_up'

        elif device_cnt == 0:
            if self.step_id not in ['device_list', 'update_device']:
                self.header_msg = 'inactive_no_devices'

        elif device_cnt == inactive_device_cnt:
            self.header_msg = f'inactive_all_devices'

        if self.header_msg:
            errors = {'base': self.header_msg}

        return self.header_msg
