
from ..global_variables import GlobalVariables as Gb
from ..const            import (EVLOG_ALERT, EVLOG_ATTENTION, NOT_SET,
                                APPLE_SERVER_ENDPOINT_IPv4,
                                ALERT_CRITICAL, ALERT_APPLE_ACCT, ALERT_DEVICE, ALERT_STARTUP, ALERT_OTHER,
                                NOTIFY)
from ..const_config     import (CONF_ICLOUD_REQUESTS_USE_IPV4, NEXT_UPDATE, )
from ..const_char       import (CRLF, NBSP2, CRLF_DOT, NL3, NL4, RED_ALERT, )

from ..startup          import start_ic3
from ..support          import test_controls as TEST
from ..utils.utils      import (instr, is_empty, isnot_empty, list_add, list_del, is_running_in_event_loop,)
from ..utils.time_util  import (time_now, time_now_secs, mins_since, format_time_age, format_age,
                                secs_to_time, secs_since, )
from ..utils.messaging  import (_evlog, _log, more_info, add_log_file_filter,
                                post_event, post_alert, post_greenbar_msg, post_error_msg, update_alert_sensor,
                                log_info_msg, log_error_msg, log_debug_msg, log_warning_msg,
                                log_exception, )
from ..utils.rawdata_logging import (log_data_unfiltered, )

from ..utils            import file_io

#----------------------------------------------------------------------------
import aiohttp
import asyncio
import datetime as dt

from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import (track_time_interval, )

STATUS_MESSAGE_DOTS = '🟨🟨🟨🟨🟥'

# The total timeout includes the DNS lookup. The executor thread waits a little longer
# than the request can take so the request timeout is always reported first.
INTERNET_TEST_TIMEOUT   = aiohttp.ClientTimeout(total=6, connect=4)
INTERNET_TEST_WAIT_SECS = 9

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   CONNECTION ERROR HANDLER
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
class InternetConnection_ErrorHandler:

    def __init__(self):
        self.initialize_variables()
        self.initialize_variables_test_mode()

    def initialize_variables_test_mode(self):
        # Do not request update in icloud_session_requests. let 1-min timer expire
        self.internet_error_test_timeout = False


    def initialize_variables(self):
        self.internet_error_msg  = ''  # response msg/status_code (icloud_session_requests)
        self.internet_error_code = ''

        self.internet_error_secs = 0
        self.internet_went_offline_secs = 0
        self.status_msg_dot_cnt  = 0
        self.status_msg_bar      = ''
        self.icloud_check_cnt    = 0
        self.is_status_check_running = False    # check_internet_connection is running

        self.status_check_cnt    = 0
        self.status_check_secs   = 0
        self.icloud3_restart_needed = False
        self.internet_is_available     = False
        self.all_apple_accts_refreshed = True
        self.internet_error_notify_msg_sent = False
        self.notify_Device       = None
        self.log_level_save      = Gb.log_level
        self.data                = None
        start_ic3.set_log_level('rawdata')

        self.status_check_interval_secs = 5
        self.status_check_secs          = 20
        self.status_check_interval      = dt.timedelta(seconds=self.status_check_interval_secs)
        self.cancel_status_check_timer_fct = None

#----------------------------------------------------------------------------
    def start_internet_error_handler(self):
        '''
        Setup the internet connection error monitor.
        '''
        if Gb.internet_error is False:
            return

        # Already running. Startup (icloud3_main stage 4-5-6) and the 5-sec
        # handler can both request the start in the same cycle.
        if self.cancel_status_check_timer_fct:
            log_info_msg("Internet Error Handler > Already running, Start request ignored")
            return

        self.icloud3_restart_needed = False
        self.internet_error_secs = time_now_secs()
        self.internet_went_offline_secs = time_now_secs()
        self.status_check_secs   = 20
        self.log_level_save = Gb.log_level
        start_ic3.set_log_level('rawdata')

        # Tracking is not paused. Only the Apple requests stop (icloud3_main and
        # icloud_data_handler check Gb.internet_error) and Waze is not called. The Mobile
        # App updates reach HA over the local network and are still processed. Pausing
        # all devices dropped them and the recovery resumed devices the user had
        # paused (12/12)
        for Device in Gb.Devices:
            if Device.is_tracking_paused is False and Device.is_data_source_ICLOUD:
                Device.write_ha_sensor_state(NEXT_UPDATE, f"{RED_ALERT}OFFLINE")

        self.update_internet_connection_status_msg()
        self.schedule_next_status_check()
        self.update_internet_connection_status_msg()

#----------------------------------------------------------------------------
    @property
    def is_active(self):
        '''
        The error is set or the handler is still running. The status check clears
        Gb.internet_error when the Internet test passes so its own refreshClient can be
        sent. Apple has not answered yet, the tracking loop must not send its Apple
        requests until the handler ends (refreshClient sent during the error 12/12)
        '''
        return Gb.internet_error or self.cancel_status_check_timer_fct is not None

#----------------------------------------------------------------------------
    def schedule_next_status_check(self):
        '''
        Start ha time_interval callback. Refresh display indicator every 5-secs
        to show activity. The check_internet_connection will check the internet
        status every 20-secs.
        '''

        # Never leave a previous timer running. Overwriting the handle would
        # leave it uncancellable and it would keep firing every 5-secs.
        self.cancel_status_check_timer()

        self.cancel_status_check_timer_fct = track_time_interval(Gb.hass,
                                    self.check_internet_connection,
                                    self.status_check_interval,
                                    cancel_on_shutdown=True)

#----------------------------------------------------------------------------
    def cancel_status_check_timer(self):
        '''
        Cancel the status check timer if it is running and clear the handle.
        '''
        if self.cancel_status_check_timer_fct:
            self.cancel_status_check_timer_fct()
            self.cancel_status_check_timer_fct = None

#----------------------------------------------------------------------------
    def check_internet_connection(self, check_time=None):
        '''
        See if the intenet is back up.
        If it is still down:
            - Display the Internet Connection Error messages after 1-min
            - Update the icloud3_alert sensor after 2-mins
        if it is back up:
            - clear the alert message and EvLog status msg
            - Resume tracking
        '''

        # The timer fires every 5-secs even if the last check is still running. A check
        # waiting on a slow Apple login (1-2 mins) let another check start every 20-secs
        # and each one posted the 'Internet Connection Available' msg when it finished
        # (gkelly 12/03)
        if self.is_status_check_running:
            return

        self.is_status_check_running = True
        try:
            self._check_internet_connection()
        finally:
            self.is_status_check_running = False

#----------------------------------------------------------------------------
    def _check_internet_connection(self):

        # Initial internet check before first status msg. Only do it on the first 5-sec
        # tick. status_check_cnt is still 0 on the next 3 ticks and each one ran another
        # check, tying up an executor thread for each one when the internet was down.
        if self.status_check_cnt == 0 and self.status_check_secs == 20:
            self.is_internet_available()

        self.status_check_secs -= 5
        self.update_internet_connection_status_msg()

        # Check status when the check_secs reaches 0 (every 20-secs)
        if self.status_check_secs > 0:
            return

        self.status_check_cnt += 1
        self.status_check_secs = 20
        self.internet_is_available = self.is_internet_available()

        if self.internet_is_available:
            self.all_apple_accts_refreshed = self.refresh_all_apple_accts()

            if self.all_apple_accts_refreshed:
                self.internet_connection_is_available_again()
                return

        # Internet has been down for 1-min
        if self.status_check_cnt == 3:
            self.display_internet_error_msg()

        if (mins_since(self.internet_error_secs) >= 2
                and self.internet_error_notify_msg_sent is False):
            self.internet_error_notify_msg_sent = True
            update_alert_sensor(Source=Gb, name=ALERT_CRITICAL,
                                error='internet_error',
                                alert_msg=( f"Internet Error detected at "
                                            f"{secs_to_time(self.internet_error_secs)}"))
            post_event(f"Alert Sensor Updated > Internet Error detected at "
                            f"{secs_to_time(self.internet_error_secs)}")

#----------------------------------------------------------------------------
    def is_internet_available(self):
        '''
        See if the internet is available by sending a data request to the Apple url used to
        validate apple_id/passwords via the https requests handler.

        This it's also called from __init__.py

        Return:
            True  - Internet is available
            False - Internet is not available

        This runs in an executor thread. The request is run on the HA event loop with HA's
        aiohttp session (async_internet_available) and this thread waits for the result.
        The aiohttp total timeout includes the DNS lookup. The requests module timeout
        does not, so a DNS lookup with the internet down could wait well past it.

        This must not be called from the event loop. Waiting there for a coroutine that
        needs the event loop to run would deadlock it. The current status is returned.

        Data returned:
            Internet available (Apple returns 401 Unauthorized):
                data={'url': 'https://setup.icloud.com/setup/authenticate/interneterrortest',
                'code': 401, 'ok': True, 'error': ''}

            Internet not available:
                data={'url': 'https://setup.icloud.com/setup/authenticate/interneterrortest',
                'code': 104, 'ok': False, 'error': 'InternetError-ConnectTimeout'}
        '''
        url = 'https://setup.icloud.com/setup/authenticate/interneterrortest'

        if is_running_in_event_loop():
            log_error_msg("Internet Connection Test > Called from the Event Loop, Not Run")
            return not Gb.internet_error

        future = None
        try:
            future = asyncio.run_coroutine_threadsafe(
                                self.async_internet_available(url), Gb.hass.loop)
            self.data = future.result(timeout=INTERNET_TEST_WAIT_SECS)

        except Exception as err:
            if future is not None:
                future.cancel()
            self.data = {'url': url, 'code': 104, 'ok': False,
                         'error': f"InternetError-{err.__class__.__name__}"}

        Gb.internet_error = self.data['error'].startswith('InternetError')
        self.internet_error_code = self.data['code']

        if self.is_testing_internet_error(inet_chk=True):
            Gb.internet_error = True

        return not Gb.internet_error

#............................................................................
    async def async_internet_available(self, url):
        '''
        Send the internet connection test request using HA's shared aiohttp session.
        Any response from Apple means the internet is available. The shared session
        must not be closed.
        '''
        data = {'url': url, 'code': 104, 'ok': False, 'error': 'InternetError-'}

        try:
            session = async_get_clientsession(Gb.hass)
            async with session.get(url, timeout=INTERNET_TEST_TIMEOUT,
                                        allow_redirects=False) as response:
                data['code']  = response.status
                data['ok']    = True
                data['error'] = ''

        except TimeoutError:
            data['error'] += 'ConnectTimeout'
            data['code']   = 104
        except aiohttp.ClientError as err:
            data['error'] += f"ConnectionError ({err.__class__.__name__})"
            data['code']   = 105
        except Exception as err:
            log_exception(err)
            data['error'] += 'Other'
            data['code']   = 500

        return data

#----------------------------------------------------------------------------
    def refresh_all_apple_accts(self):
        '''
        Cycle through each apple account and see if a refresh_client yields in a 200 response code.
        If all account have a 200, then their icloud.com endpoint is back on line and connection error
        processing will end.

        If there is not a 200, the icloud3_restart_needed is set to True and the account with the error will
        be restarted. This should handle ConnectionReset type of errors where just resuming tracking will
        not work because the apple acct is not reachable.

        return:
        - True: All Apple accounts were refreshed
        - False: An Apple account failed to refresh
        '''

        self.icloud_check_cnt += 1

        if self.is_testing_internet_error(icloud_chk=True):
            return False

        # When starting iCloud3, the Apple accounts have not been logged into yet
        # so we can not check icloud.com access by refreshing the device data
        if is_empty(Gb.AppleAcct_by_apple_id):
            self.icloud3_restart_needed = True
            return True

        # Refresh the device data for each Apple acct
        from .apple_acct import is_auth_in_progress
        for apple_id, AppleAcct in Gb.AppleAcct_by_apple_id.items():
            if (AppleAcct is None
                    or AppleAcct.is_AADevices_setup_complete is False):
                self.icloud3_restart_needed = True
                return False

            # A login is still running (slow network). Check again in 20-secs instead
            # of sending a refreshClient that gets a 450 and waits for the login
            if is_auth_in_progress(apple_id):
                log_info_msg(f"Internet Error Handler > {AppleAcct.apple_user}, "
                            f"Authentication in progress, Apple Acct not refreshed")
                return False

            try:
                iCloudSession = AppleAcct.iCloudSession
                response_cnt  = iCloudSession.response_cnt if iCloudSession else 0

                was_data_refreshed = AppleAcct.refresh_icloud_data()
                if was_data_refreshed is False:
                    self.icloud3_restart_needed = True
                    return False

                # refresh_icloud_data returns True even when its request got no answer
                # (connection error). Apple did not answer, the Internet is still down.
                if iCloudSession and iCloudSession.response_cnt == response_cnt:
                    log_info_msg(f"Internet Error Handler > {AppleAcct.apple_user}, "
                                f"No response from Apple")
                    return False

                # Apple answered so the Internet is up, but the reauth failed (token 421,
                # Password signin refused or paused). Do not wait for the login here, the
                # keep alive login retry signs in again. It does not run while
                # Gb.internet_error is set (12/11)
                if AppleAcct.login_successful is False:
                    log_info_msg(f"Internet Error Handler > {AppleAcct.apple_user}, "
                                f"Apple responded, Login Failed, Left to the Login Retry")

            except Exception as err:
                log_exception(err)

        return True

#----------------------------------------------------------------------------
    def internet_connection_is_available_again(self):
        '''
        Internet is back up, reset the connection error variables and post the necessary events
        '''
        # Already handled. A check that finished after the error was reset has nothing
        # to report ('Internet Connection Error at 00:00:00 for less than 1-min')
        if Gb.internet_error is False and self.internet_went_offline_secs == 0:
            return

        data_source_not_set_Devices = [Device
                                    for Device in Gb.Devices
                                    if (Device.dev_data_source == NOT_SET)]

        # If internet is available on the first ping, then it probably means icloud.com is down,
        # the session is now invalid or the connection has been
        # If no connection during startup, restart. Otherwise, resume all tracking
        if (isnot_empty(data_source_not_set_Devices)
                or Gb.is_icloud3_initial_startup
                or self.icloud3_restart_needed):
            event_msg =(f"Internet Connection Available at {secs_to_time(time_now_secs())}, "
                        f"Down for-{format_age(self.internet_went_offline_secs, xago=False)}, "
                        f"Restarting")

            Gb.was_icloud3_restart_requested = True
            Gb.AppleAcct_by_apple_id     = {}
            Gb.iCloudSession_by_apple_id = {}
            Gb.upw_valid_by_apple_id     = {}
            Gb.upw_code_by_apple_id      = {}

        else:
            event_msg =(f"Internet Connection Available at {secs_to_time(time_now_secs())}, "
                        f"Down for-{format_age(self.internet_went_offline_secs, xago=False)}")

            # Tracking was not paused, nothing to resume. Devices whose next update time
            # passed during the error are updated by the next 5-sec loop. Replace the
            # OFFLINE msg with the next update time
            for Device in Gb.Devices:
                try:
                    if (Device.is_tracking_paused is False
                            and Device.is_data_source_ICLOUD
                            and Device.FromZone_NextToUpdate):
                        Device.write_ha_sensor_state(NEXT_UPDATE,
                                    Device.FromZone_NextToUpdate.sensors[NEXT_UPDATE])
                except Exception as err:
                    log_exception(err)

        if mins_since(self.internet_went_offline_secs) <= 1:
            event_msg =(f"Internet Connection Error at "
                        f"{secs_to_time(self.internet_went_offline_secs)} "
                        f"for less than 1-min")

        self.reset_internet_error(reset_test_control_flags=True)

        post_event(f"{EVLOG_ATTENTION}{event_msg}")
        log_error_msg(f"iCloud3 Alert > {event_msg}")

        update_alert_sensor(Source=Gb, name=ALERT_CRITICAL, clear=True)

#----------------------------------------------------------------------------
    def update_internet_connection_status_msg(self):
        '''
        Display the offline message. Show a progress bar that refreshes on 5-sec
        interval while checking the status
        '''

        if self.status_check_secs < 0:
            self.status_check_secs = 20

        status_msg_dot_cnt = int(5 - self.status_check_secs/5)
        status_bar_base = '' if self.status_check_cnt % 2 == 0 else STATUS_MESSAGE_DOTS
        self.status_msg_bar = f"{status_bar_base}{STATUS_MESSAGE_DOTS[:status_msg_dot_cnt]}"

        if self.all_apple_accts_refreshed:
            mode_msg = '⚡ Internet Test'
        else:
            mode_msg = (f"⚡ Internet Test Completed, Connection Available"
                        f"{CRLF}🍎 icloud.com Test")

        post_greenbar_msg(
                f"Internet Error detected at "
                f"{format_time_age(self.internet_error_secs, xago=True)}, Apple Requests Paused"
                f"{CRLF}{mode_msg} "
                f"#{self.status_check_cnt+1} > "
                f"{self.status_check_secs:0>2}s"
                f"{NBSP2}{self.status_msg_bar}")

#----------------------------------------------------------------------------
    def is_testing_internet_error(self, inet_chk=None, icloud_chk=None):

        if TEST.INTERNET_ERROR is False:
            return False

        if inet_chk is True and self.status_check_cnt <= TEST.INTERNET_ERROR_COUNTER:
            return True

        if icloud_chk is True and self.icloud_check_cnt <= TEST.INTERNET_ERROR_COUNTER:
            return True

        return False

#----------------------------------------------------------------------------
    def reset_internet_error(self, reset_test_control_flags=None):
        self.cancel_status_check_timer()

        if self.internet_error_secs > 0:
            post_greenbar_msg('')
            self.initialize_variables_test_mode()
            if reset_test_control_flags is True:
                TEST.INTERNET_ERROR = False
                TEST.INTERNET_ERROR_AFTER_STARTUP = False

        self.initialize_variables()
        start_ic3.set_log_level(self.log_level_save)
        Gb.icloud_io_request_secs = 0
        Gb.internet_error = False

#----------------------------------------------------------------------------
    def ha_system_network_ipv6_info(self):
        '''
        Extract the hassio_network_info from hass.data and determine if IPv6
        is disabled.

        Return:
            - Disabled = None
            - Enabled  = [interface-name (end0), method(auto), primary (True), enabled (True)]

        {'interface': 'wlan0', 'type': 'wireless', 'enabled': False, 'connected': False, 'primary': False,
                'mac': '2C:CF:67:4E:40:AA',
            'ipv4': {'method': 'disabled', 'address': [], 'nameservers': [], 'gateway': None, 'ready': False},
            'ipv6': {'method': 'disabled', 'addr_gen_mode': 'default', 'ip6_privacy': 'default',
                'address': [], 'nameservers': [], 'gateway': None,
                'ready': False}, 'wifi': None, 'vlan': None}
        {'interface': 'end0', 'type': 'ethernet', 'enabled': True, 'connected': True, 'primary': True,
                'mac': '2C:CF:67:4E:40:A8',
            'ipv4': {'method': 'auto',
                'address': ['10.0.2.200/24'], 'nameservers': ['10.0.2.1'], 'gateway': '10.0.2.1',
                'ready': True},
            'ipv6': {'method': 'auto', 'addr_gen_mode': 'default', 'ip6_privacy': 'default',
                'address': ['fe80::802:b59f:10ee:face/64'], 'nameservers': [], 'gateway': None,
                'ready': False}, 'wifi': None, 'vlan': None}
        '''
        try:
            hassio_network_info = Gb.hass.data.get('hassio_network_info', {})
            self._log_hassio_network_info(hassio_network_info)

            if hassio_network_info:
                interfaces = hassio_network_info.get('interfaces', {})
                for interface in interfaces:
                    if interface['ipv6']['method'] != 'disabled':
                        return [interface['interface'], interface['ipv6']['method']]
        except:
            pass

        return None

#----------------------------------------------------------------------------
    def display_internet_error_msg(self):

        if Gb.icloud_io_request_secs > 0:
            ipv6_info   = self.ha_system_network_ipv6_info()
            # The auth urls always use IPv4. All iCloudSession requests use IPv4 when
            # 'icloud_requests_use_ipv4' is set
            is_auth_url = Gb.last_url_requested.startswith(
                                    tuple(APPLE_SERVER_ENDPOINT_IPv4.values()))
            is_all_ipv4 = Gb.conf_tracking.get(CONF_ICLOUD_REQUESTS_USE_IPV4, False)

            # This should never occur since these urls are using IPv4 but check anyway
            if ipv6_info and is_auth_url:
                alert_msg =(f"{RED_ALERT}IPv6 DETECTED > Apple Authentication "
                            f"server does not support IPv6 requests."
                            f" HA Network setting for IPv6 "
                            f"`{ipv6_info[0]}` is `{ipv6_info[1]}`.")
            elif ipv6_info and is_all_ipv4:
                _host = Gb.last_url_requested.split('/')[2] \
                            if Gb.last_url_requested.count('/') >= 2 else Gb.last_url_requested
                alert_msg =(f"{RED_ALERT}ERROR REQUESTING APPLE DATA > "
                            f"The request to `{_host}` failed. "
                            f"Apple requests are set to use IPv4 only "
                            f"(Configure > iCloud3 Operational Parameters > "
                            f"Always Use IPv4)."
                            f" HA Network setting for IPv6 "
                            f"`{ipv6_info[0]}` is `{ipv6_info[1]}`.")
            else:
                alert_msg =(f"{RED_ALERT}ERROR REQUESTING APPLE DATA > "
                            f"Either an error occurred sending "
                            f"the Authentication or Location request "
                            f"or the Apple location server did not respond.")

                # IPv6 is enabled and the IPv4 parameter is off (it is on only when
                # ipv6_info is empty here). Suggest forcing IPv4 for the Apple requests.
                if ipv6_info:
                    alert_msg +=(f" HA Network setting for IPv6 "
                                f"`{ipv6_info[0]}` is `{ipv6_info[1]}`. If this "
                                f"continues, try sending Apple requests over IPv4 only "
                                f"(Configure > iCloud3 Operational Parameters > "
                                f"Always Use IPv4).")
            # alert_msg+=(f"{CRLF}1. Go to HA Devices & settings > System > Network"
            #             f"{CRLF}2. Change IPv6 to `disabled`. Then Restart HA")
            post_alert(alert_msg)

        # HTTPSConnectionPool(host='p123-fmipweb.icloud.com', port=443):
        # Max retries exceeded with url:
        # /fmipservice/client/web/refreshClient
        # ?clientBuildNumber=2021Project52&clientMasteringNumber=2021B29
        # &ckjsBuildVersion=17DProjectDev77&clientId=8e21d75c-ed78-11f0-83e0-2ccf674e40a8
        # &dsid=186297810 (Caused by NameResolutionError("HTTPSConnection(host=
        # 'p123-fmipweb.icloud.com', port=443):
        # Failed to resolve 'p123-fmipweb.icloud.com' ([Errno -3] Try again)")),
        try:
            # Result msg = HTTPSConnectionPool Error, Max retries exceeded with url,
            # Failed to resolve 'p123-fmipweb.icloud.com' ([Errno -3] Try again)
            _internet_error_msg = self.internet_error_msg.split(':')
            _display_msg =  _internet_error_msg[0].split('(')[0] + 'Error, '
            _display_msg += _internet_error_msg[1].lstrip() + ', '
            _display_msg += _internet_error_msg[3].lstrip()
        except:
            _display_msg = self.internet_error_msg

        post_alert( f"INTERNET ERROR DETECTED > "
                    f"Checking status every 20-secs, Apple location requests are paused, "
                    f"Mobile App updates are still processed, "
                    f"{_display_msg}, "
                    f"Error Code-{self.internet_error_code}, Possible causes:"
                    f"{CRLF_DOT}An Internet Conn Error (Internet, WiFi, Router is down)"
                    f"{CRLF_DOT}Apple is not available (`www.icloud.com` is down)"
                    f"{CRLF}")


        post_event( f"{EVLOG_ATTENTION}Internet Error detected at "
                    f"{secs_to_time(self.internet_error_secs)}, "
                    f"{self.internet_error_msg}, "
                    f"Error-{self.internet_error_code}")

#----------------------------------------------------------------------------
    def _log_hassio_network_info(self, hassio_network_info):
        interfaces = hassio_network_info.get('interfaces', {})
        msg = ''
        for interface in interfaces:
            _interface = interface.copy()
            ipv4 = _interface.pop('ipv4', {})
            ipv6 = _interface.pop('ipv6', {})
            if msg: msg += f"{NL4}❗ "
            msg += (f" {interface['interface']}-{_interface}, "
                    f"{NL4}❗   ipv4-{ipv4}"
                    f"{NL4}❗   ipv6-{ipv6}")

        title = f"{NL3}🔻 HASSIO NETWORK CONFIGURATION (HA Settings > System > Network)"
        if msg == '': msg = 'No network interface parameters found'
        log_data_unfiltered(f"{title}", msg)
