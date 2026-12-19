
'''
Customized version of pyicloud.py to support iCloud3 Custom Component

Platform that supports importing data from the iCloud Location Services
and Find My Friends api routines. Modifications to pyicloud were made
by various people to include:
    - Original pyicloud - picklepete & Quantame
                        - https://github.com/picklepete

    - Updated and maintained by - Quantame
    - 2fa developed by          - Niccolo Zapponi (@nzapponi)
    - Find My Friends component - Z Zeleznick
    - SRP, Terms of Use and Fido2 components - Tim Laing (@timlaing - https://github.com/timlaing/pyicloud)


'''

from ..global_variables     import GlobalVariables as Gb
from ..const                import (EVLOG_NOTICE, EVLOG_ALERT,
                                    APPLE_SERVER_ENDPOINT, TRUST_COOKIE_NAME,
                                    HIGH_INTEGER, HTTP_RESPONSE_CODES,
                                    APPLE_ACCT_SRP_RETRY_MIN_GAP_SECS, SIGNIN_CONN_REFUSED_CODE, )
from ..const_config         import (CONF_AUTH_METHODS, CURRENT, PUSH, TEXT, TEXT_1, TEXT_2, HWKEY,
                                    CONF_APPLE_ACCT, CONF_PASSWORD, AUTH_METHOD_FNAME, )
from ..const_char           import (LINK, RLINK, LLINK, DOTS, RED_X, NL3, CRLF_DOT, CRLF_STAR,
                                    CRLF_CHK, CRLF_HDOT, RARROW, )
from ..utils.utils          import (instr, is_empty, isnot_empty, list_add, list_del, list_to_str, dict_del,
                                    encode_password, decode_password, apple_user, is_running_in_event_loop, )
from ..utils                import file_io
from ..support              import test_controls as TEST
from ..utils.time_util      import (time_now, time_now_secs, secs_to_time, s2t, apple_server_time,
                                    secs_since, secs_to_hhmm, next_min_mark_secs, format_date,
                                    format_secs_since, format_age, format_time_age )
from ..utils.messaging      import (post_event, post_alert, post_alert, post_error_msg,
                                    post_greenbar_msg, update_alert_sensor, post_rawdata,
                                    _evlog, _log, more_info, add_log_file_filter,
                                    log_info_msg, log_error_msg, log_debug_msg, log_warning_msg,
                                    log_exception, log_banner, )
from ..utils                import gps
from ..startup              import config_file
from .apple_acct_devices    import iCloud_AppleAcctDevices
from .srp_password          import SrpPassword
from .icloud_hwkey          import iCloud_HwKey
from .                      import icloud_requests_io  as icloud_io
from .icloud_cookie_jar     import PyiCloudCookieJar
import http.cookiejar as cookielib

#--------------------------------------------------------------------
from typing                 import TYPE_CHECKING, Any, NoReturn, Optional, Union, cast
from uuid                   import uuid1
from os                     import path
from re                     import match
import srp
import hashlib
from time                   import sleep
import threading
import base64
import logging
LOGGER = logging.getLogger(f"icloud3.pyicloud_ic3")

#--------------------------------------------------------------------
HEADER_DATA = {
    "X-Apple-ID-Account-Country": "account_country",
    "X-Apple-ID-Session-Id": "session_id",
    "X-Apple-Session-Token": "session_token",
    "X-Apple-TwoSV-Trust-Token": "trust_token",
    "scnt": "scnt",
}

# Max age of a signin token_info. config_flow logs in within a second of
# validating, so anything older is from an unrelated validation and the
# token it carries may already be dead.
SRP_SIGNIN_TOKEN_INFO_MAX_AGE_SECS = 60

# Minimum time between two SRP signin/complete (M1 password proof) requests for
# the same apple_id. Apple refuses a second proof sent seconds after the first
# with a 503. A ~30-sec gap has been seen to work, this is not a published limit.
SRP_SIGNIN_MIN_INTERVAL_SECS = 30

# Only one authentication (login) at a time for an apple_id. On a slow network a
# token accountLogin can take 1-2 mins. The location requests sent meanwhile get a
# 450 and each one started another login (5 at once, gkelly 12/03). A request that
# needs a reauth while a login is running waits for it and uses its result.
# The lock is by apple_id, not by AppleAcct object, an iCloud3 restart creates a
# new AppleAcct while the old one is still being used by the tracking loop.
AUTH_IN_PROGRESS_WAIT_SECS = 150
_auth_lock_by_apple_id = {}
_auth_started_secs_by_apple_id = {}
_auth_locks_lock = threading.Lock()

def _auth_lock(apple_id):
    with _auth_locks_lock:
        if apple_id not in _auth_lock_by_apple_id:
            _auth_lock_by_apple_id[apple_id] = threading.RLock()
        return _auth_lock_by_apple_id[apple_id]

def is_auth_in_progress(apple_id):
    '''
    An authentication (login) for this apple_id is running in another thread
    '''
    return _auth_started_secs_by_apple_id.get(apple_id, 0) > 0

# While an Auth Code is needed (is_reauth_needed), the tracking loop's reauth (Find My
# 421/450/500) sends a Password SRP signin at most this often. The token login is still
# tried on every request so tracking continues. A token refused again within minutes of
# an SRP signin (no code entered for days) otherwise sends one every 30-secs at a 15-sec
# interval and Apple throttles the account (-900007, 503) (Issue #728)
REAUTH_NEEDED_SRP_MIN_INTERVAL_SECS = 900

# How long the 2FA-pending (409) idmsa signin session is assumed to still
# accept a verify/phone request. Reusing that session is what keeps a Text
# code resend from making Apple push a new popup to every trusted device.
# Apple does not publish the real lifetime so this is deliberately short -
# an over-estimate only costs one rejected verify/phone, which falls back
# to the full password sign-in.
SRP_2FA_CHALLENGE_MAX_AGE_SECS = 600
APPLE_ACCT_ALERT_MSG_REAUTH_DAYS = [-5, 10, 20, 88, 89, 86, 87]

HEADERS_SRP = {
    "Accept": "application/json, text/javascript",
    'referer':'https://www.apple.com/',
}
HEADERS_NON_SRP = {
    "Accept": "*/*",
}
    # "Accept": "*/*",
HEADERS = {
    "Accept": "application/json, text/javascript",
    "Content-Type": "application/json",
    "X-Apple-OAuth-Client-Id": "d39ba9916b7251055b22c7f910e2ea796ee65e98b2ddecea8f5dde8d9d1a815d",
    "X-Apple-OAuth-Client-Type": "firstPartyAuth",
    "X-Apple-OAuth-Redirect-URI": "https://www.icloud.com",
    "X-Apple-OAuth-Require-Grant-Code": "true",
    "X-Apple-OAuth-Response-Mode": "web_message",
    "X-Apple-OAuth-Response-Type": "code",
    "X-Apple-OAuth-State": "",
    "X-Apple-Widget-Key": "d39ba9916b7251055b22c7f910e2ea796ee65e98b2ddecea8f5dde8d9d1a815d",
}

DEVICE_STATUS_ERROR_500 = 500
INVALID_GLOBAL_SESSION_421 = 421
APPLE_ID_AUTH_CODE_INVALID_404 = 404
AUTHENTICATION_NEEDED_421_450_500 = [421, 450, 500]
AUTHENTICATION_NEEDED_450 = 450
CONNECTION_ERROR_503 = 503

APPLE_ACCT_INVALID_USERNAME_PASSWORD_CODES = [401, 401.1, 401.2, 403, 421.1, 423, 503]

DEVICE_DATA_FILTER_OUT = [
    'features', 'scd',
    'rm2State', 'pendingRemoveUntilTS', 'repairReadyExpireTS', 'repairReady', 'lostModeCapable', 'wipedTimestamp',
    'encodedDeviceId', 'scdPh', 'locationCapable', 'trackingInfo', 'nwd', 'remoteWipe', 'canWipeAfterLock', 'baUUID',
    'snd', 'continueButtonTitle', 'alertText', 'cancelButtonTitle', 'createTimestamp',  'alertTitle',
    'lockedTimestamp', 'locFoundEnabled', 'lostDevice', 'pendingRemove', 'maxMsgChar', 'darkWake', 'wipeInProgress',
    'repairDeviceReason', 'deviceColor', 'deviceDiscoveryId', 'activationLocked', 'passcodeLength',
    ]
    # 'BTR', 'LLC', 'CLK', 'TEU', 'SND', 'ALS', 'CLT', 'PRM', 'SVP', 'SPN', 'XRM', 'NWF', 'CWP',
    # 'MSG', 'LOC', 'LME', 'LMG', 'LYU', 'LKL', 'LST', 'LKM', 'WMG', 'SCA', 'PSS', 'EAL', 'LAE', 'PIN',
    # 'LCK', 'REM', 'MCS', 'REP', 'KEY', 'KPD', 'WIP',

'''
https://developer.apple.com/library/archive/documentation/DataManagement/Conceptual/CloudKitWebServicesReference/ErrorCodes.html#//apple_ref/doc/uid/TP40015240-CH4-SW1

#Other Device Status Codes
SEND_MESSAGE_MSG_DISPLAYED = 200
REMOTE_WIPE_STARTED = 200
REMOVE_DEVICE_SUCCESS = 200
UPDATE_LOCATION_PREF_SUCCESS = 200
LOST_MODE_SUCCESS = 200
PLAY_SOUND_SUCCESS = 200
PLAY_SOUND_NEEDS_SAFETY_CONFIRM = 203
SEND_MESSAGE_MSG_SENT = 205
REMOTE_WIPE_SENT = 205
LOST_MODE_SENT = 205
LOCK_SENT = 205
PLAY_SOUND_SENT = 205
LOCK_SERVICE_FAILURE = 500
SEND_MESSAGE_FAILURE = 500
PLAY_SOUND_FAILURE = 500
REMOTE_WIPE_FAILURE = 500
UPDATE_LOCATION_PREF_FAILURE = 500
LOCK_SUCC_PASSCODE_SET = 2200
LOCK_SUCC_PASSCODE_NOT_SET_PASSCD_EXISTS = 2201
LOCK_SUCCESSFUL_2 = 2204
LOCK_FAIL_PASSCODE_NOT_SET_CONS_FAIL = 2403
LOCK_FAIL_NO_PASSCD_2 = 2406


app specific password notes
"appIdKey=ba2ec180e6ca6e6c6a542255453b24d6e6e5b2be0cc48bc1b0d8ad64cfe0228f&appleId=APPLE_ID&password=password2&protocolVersion=A1234&userLocale=en_US&format=plist" --header "application/x-www-form-urlencoded" "https://idmsa.apple.com/IDMSWebAuth/clientDAW.cgi"

--data "appIdKey=ba2ec180e6ca6e6c6a542255453b24d6e6e5b2be0cc48bc1b0d8ad64cfe0228f&appleId=APPLE_ID&password=password2&protocolVersion=A1234&userLocale=en_US&format=plist"
--header "application/x-www-form-urlencoded" "https://idmsa.apple.com/IDMSWebAuth/clientDAW.cgi"
'''

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   AADev Object - Store all of the data related to the device. It is created
#   and updated in the FindMyPhoneSvcMgr.refresh_client module and is based on the
#   device_id. The Global Variable AppleAcct.AADev_by_device_id contains the object
#   pointer for each device_id.
#
#       - content = all of the data for this device_id
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>

class AppleAcctManager(object):
    '''
    A base authentication class for the iCloud service. Handles the
    authentication required to access iCloud services.

    Usage:
        from pyicloud import AppleAcctManager
        pyicloud = AppleAcctManager('apple_id@apple.com', 'password')
        pyicloud.iphone.location()
    '''

    def __init__(   self,
                    apple_id,
                    password=None,
                    apple_server_location=None,
                    locate_all_devices=None,
                    client_id = None,
                    cookie_directory=None,
                    session_directory=None,
                    validate_aa_upw=False,
                    srp_validate_only=False,
                    config_flow_login=False):

        try:
            if validate_aa_upw is False:
                pass
            elif is_empty(apple_id):
                msg = "Apple Account apple_id is not specified"
                raise AppleAcctFailedLoginException(msg)
            elif is_empty(password):
                msg = f"Apple Account password is not specified, {apple_id}"
                raise AppleAcctFailedLoginException(msg)


            # Set before the AppleAcct is added to Gb.AppleAccts. The icloud3_alerts sensor
            # (event loop) reads it while this object is still being built (executor) (#744)
            self.alerts_by_alert_key = {}           # Items that will be added to the icloud3_alerts sensor

            # A validate-only AppleAcct (Configure/startup username/password check) is not
            # a real Apple Acct, it is never logged into and must not be listed. It is added
            # before the login so the login's alerts (Source=self) are found by alert_key_source
            if srp_validate_only is False:
                list_add(Gb.AppleAccts, self)
            self.setup_time     = time_now()
            self.user           = {"accountName": apple_id, "password": password}
            self.apple_id       = apple_id
            self.apple_user     = apple_user(apple_id)
            self.apple_user6    = self.apple_user if Gb.is_log_level_debug else f"{apple_id[:6]}…"
            self.conf_apple_acct, self.aa_idx = config_file.conf_apple_acct(self.apple_id)

            self.validate_aa_upw = validate_aa_upw

            password = decode_password(password)
            self.password = password

            apple_id_password = f"{apple_id}:{password}"
            upw = apple_id_password.encode('ascii')
            apple_id_password_bytes = base64.b64encode(upw)
            self.apple_id_password_bytes = apple_id_password_bytes.decode('ascii')

            self.locate_all_devices  = locate_all_devices if locate_all_devices is not None else True
            self.terms_of_use_update_needed = False
            self.terms_of_use_accepted      = False
            self.terms_of_use_repair_issue_posted = False   # HA Repairs issue was posted (apple_acct_support)

            self.response_code_pw           = 0
            self.was_auth_code_requested = False
            self.is_reauth_needed = False        # This is set during the authentication function
            self.is_reauth_needed_secs = \
                        Gb.restore_state_apple_accts.get(self.apple_id, {}).get('is_reauth_needed_secs', 0)

            # Time the auth code needed first detectedfunction
            self.login_auth_method    = ""
            self.login_successful     = False
            self.login_successful_srp = None
            self.auth_failed_503      = False
            self.is_authenticated     = False        # ICloud access has been authenticated via password or token

            self.HwKey                = iCloud_HwKey(self)
            self.hwkey_names          = self.auth_methods.get(HWKEY, '')

            # Keep the last time an internet request was made. Check time since
            # in icloud3_main. Longer than 1-minute indicates internet is down.
            self.last_request_secs    = 0

            self.token_pw_data        = {}
            self.token_password       = password
            self.account_locked       = False       # set from the locked data item when authenticating with a token
            self.account_name         = ''
            self.name                 = ''
            self.account_country_code = ''          # accountCountryCode fro data when token was refreshed
            self.srp_upw_valid_secs   = 0           # time when the srp password was validated and accepted
            self.fmly_missing_cnt_by_prs_id       = {}  # Refreshes in a row without a Family member's devices
            self.fmly_missing_retry_secs_by_prs_id = {}  # No refresh for that member's Devices until this time

            self.config_flow_login   = config_flow_login  # Indicates this AppleAcct object is beinging created from config_flow
            self.auth_code           = None          # Initial value sets forms > reauth > request_code
            self.is_auth_alert_displayed = False
            self.update_requested_by = ''

            if apple_server_location is None:
                self.apple_server_location = 'usa'
            else:
                self.apple_server_location = f"{apple_server_location},".split(',')[0]

            # GPS returned by Apple servers in China is GCJ02 or BD09 coded, convert to WGS84
            self.china_gps_coordinates    = ''  if instr(apple_server_location, ',') is False \
                                                else apple_server_location.split(',')[1]
            self._setup_apple_server_url()

            self.cookie_directory   = Gb.icloud_cookies_directory
            self.session_directory  = Gb.icloud_session_directory
            self.cookie_filename_base = self.make_cookie_filename_base_from_apple_id()
            self.findme_url_root    = None # iCloud url initialized from the accountLogin response data

            self.iCloudSession      = None
            self.AADevices          = None # AppleAcct_ic3 object for Apple Device Service used to refresh the device's location

            self.session_data       = {}
            self.dsid               = ''
            self.session_id         = ''
            self.trust_token        = ''
            self.untrusted_trust_token = ''   # Last token blanked by untrust_session_and_authenticate
            self.srp_service_error  = ''      # signin/complete serviceErrors code ('-20101')
            self.trust_token_expire_in_days = HIGH_INTEGER
            self.session_token      = ''
            self.scnt               = ''
            self.client_id          = client_id or (f"auth-{str(uuid1()).lower()}")

            # login/setup error information
            self.error_codes  = ''
            self.error_secs   = 0
            self.error_reason = ''
            self.error_next_retry_secs = 0
            self.error_retry_cnt = 0

            add_log_file_filter(password)

            self._setup_iCloudSession()
            self._initialize_variables()

            # Lightweight Username/Password validation only. The session has been
            # set up so a SRP signin/init+signin/complete can be sent to verify
            # the credentials (see validate_upw_via_srp), but the full login,
            # data refresh and global AppleAcct registration are skipped.
            if srp_validate_only:
                return

            self.authenticate_and_refresh_data()

            Gb.AppleAcctLoggingInto = self    # Identifies a partial login that might have failed

            # A Configure login (Update Apple Acct) or a startup login replaces an existing
            # AppleAcct. The Devices still use the old one until iCloud3 restarts. It must not
            # reauthenticate (refreshClient 450), it shares the cookie/session files.
            Old_AppleAcct = Gb.AppleAcct_by_apple_id.get(apple_id)
            if Old_AppleAcct is not None and Old_AppleAcct is not self:
                Old_AppleAcct.is_replaced = True

            Gb.AppleAcct_by_apple_id[apple_id] = self
            Gb.AppleAcct_password_by_apple_id[apple_id] = password

            # A 421 may mean the cookies have expired an an authentication is
            # needed. But we do not exactly know yet
            if (self.is_authenticated is False
                    and self.response_code == 421):
                post_alert( f"Apple Acct > {self.apple_user}, "
                            f"Resetting cookie and session files, "
                            f"Retrying Authentication and data refresh")
                self.delete_cookie_and_session_files()
                self._setup_iCloudSession()
                self._initialize_variables()
                self.authenticate_and_refresh_data()

        except Exception as err:
            log_exception(err)

        return

#----------------------------------------------------------------------------
    def authenticate_and_refresh_data(self):
        '''
        Authenticate the icloud acct and refresh the icloud data
        This is not done during the startup process and the apple_id/password is being
        validated
        '''
        log_banner('start', self.apple_user)

        self.login_successful = self.authenticate()

        log_banner('mid', self.apple_user)

        if self.login_successful:
            self.setup_error(None)
            # A startup login retry worked, the 'Login Failed ... Login Retry' alert is stale
            update_alert_sensor(Source=self, error='login_failed', clear=True)
            update_alert_sensor(Source=self, error='apple_acct_locked', clear=True)
            self.get_trusted_devices()

            post_greenbar_msg(f"Apple Acct > {self.apple_user}, Refresh Location Data")

            self.refresh_icloud_data(locate_all_devices=True)

            log_banner('finish', self.apple_user)
            return True
        # error_reason is the response code description (401-Invalid Username/Password)
        self.setup_error(self.response_code)

        if self.validate_aa_upw is False:
            # Apple says the Apple Acct is locked (serviceError -20209 or dsInfo 'locked'). Post the
            # locked alert instead of the generic 'unknown Apple Acct or Acct locked' one.
            # The key is aas.REPAIR_ISSUE_ACCT_LOCKED (start_ic3._check_apple_acct_status_issues
            # posts the same alert at startup), not imported to avoid a circular import.
            if self.account_locked:
                post_alert( f"Login or Authentication Failed, "
                        f"Apple Acct is Locked, "
                        "Location data not refreshed")
                update_alert_sensor(Source=self, error='login_failed', clear=True)
                update_alert_sensor(Source=self, error='apple_acct_locked',
                                    alert_msg=f"{self.apple_user} > Apple Acct is Locked")
            else:
                post_alert( f"Login or Authentication Failed, "
                        f"{self.error_reason}, "
                        f"Server-{self.apple_server_location}, "
                        "Location data not refreshed")
                update_alert_sensor(Source=self, error='login_failed',
                                    alert_msg=( f"{self.apple_user} > Login Failed, "
                                                f"{self.error_reason}"))

        log_banner('finish', self.apple_user)
        return False

#----------------------------------------------------------------------------
    def _initialize_variables(self):
        '''
        Initialize the AppleAcct variables
        '''

        log_info_msg(f"{self.apple_user}, Initialize AppleAcct Service, Set up iCloud Location Services connection")

        self.data      = {}
        self.params    = {  "clientBuildNumber": "2021Project52",
                            "clientMasteringNumber": "2021B29",
                            "ckjsBuildVersion": "17DProjectDev77",
                            "clientId": self.client_id[5:],  }

        self.was_ha_display_orange_reauth_button_sent = False
        self.last_refresh_secs           = time_now_secs()
        self.token_auth_cnt              = 0
        self.last_token_auth_secs        = 0
        self.password_auth_cnt           = 0
        self.last_password_auth_secs     = 0
        self.srp_signin_sent             = False  # authenticate() sent a signin/init request
        self.reauth_srp_skip_posted_secs = -1     # SRP time of the last 'skipped' Event Log msg
        self.auth_code_reminder_cnt      = 0      # Auth Code needed reminders posted (aas.remind_auth_code_needed)

        self.response_code_pw            = 0
        self.login_successful            = False
        self.is_replaced                 = False  # A new AppleAcct for this apple_id was logged into
        self.login_retry_secs            = 0      # Signin failed, next retry time (aas.keep_apple_accts_alive)
        self.login_retry_cnt             = 0
        self.login_successful_srp        = None   # None=SRP not done, True=OK, False=Failed
        self.auth_failed_503             = False
        self.is_authenticated            = False  # ICloud access has been authenticated via pw or token
        self.login_request_secs          = 0      # Time the last accountLogin request took
        self.findme_450_cnt              = 0      # refreshClient 450 responses in a row
        self.location_refused_alert_posted = False

        self.trusted_phone_data          = []
        self.trusted_phone_number_by_devid = {}
        self.auth_type                   = 'hsa2'
        self.security_code_locked        = False
        self.security_code_cooldown      = False

        # AppleAcct tracking method and raw data control objects
        self.AADev_by_device_id      = {}   # Device data for tracked devices, updated in Pyicloud icloud.refresh_client
        self.AADev_items             = []   # List of all AADev objects used to find non-tracked device data

        # iCloud Device information - These is used verify the device, display on the EvLog and in the Config Flow
        # device selection list on the iCloud3 Devices screen
        self.device_id_by_aadev_dname         = {}  # Example: {'Gary-iPhone': 'n6ofM9CX4j...'}
        self.aadev_dname_by_device_id         = {}  # Example: {'n6ofM9CX4j...': 'Gary-iPhone14'}
        self.device_info_by_aadev_dname       = {}  # Example: {'Gary-iPhone': 'Gary-iPhone (iPhone 14 Pro; iPhone15,2)'}
        self.device_model_name_by_aadev_dname = {}  # Example: {'Gary-iPhone': 'iPhone 14 Pro'}
        self.device_model_info_by_aadev_dname = {}  # {'Gary-iPhone': [raw_model, model, model_display_name]}
        self.dup_icloud_dname_cnt             = {}  # Used to create a suffix for duplicate devicenames
                                                    # {'Gary-iPhone': ['iPhone15,2', 'iPhone', 'iPhone 14 Pro']}
        self.first_name_by_prs_id             = {}  # Device owner's first name from the Apple device data
                                                    # {None: 'Gary', 'NDM0NTU2NzE3': 'Lillian'} (None=acct owner)

        # self.AppleAcct.AADev_items                  = []
        # self.AppleAcct.aadev_dname_by_device_id         = {}
        # self.AppleAcct.device_id_by_aadev_dname         = {}
        # self.AppleAcct.device_info_by_aadev_dname       = {}
        # self.AppleAcct.device_model_info_by_aadev_dname = {}
        # self.AppleAcct.device_model_name_by_aadev_dname = {}


#------------------------------------------------------------------------------
    def _setup_apple_server_url(self):
        '''
        Set up the icloud.com server endpoint urls for China (icloud.com.cn)
        '''
        if self.apple_server_location.startswith('.'):
            endpoint_suffix = f"icloud.com{self.apple_server_location}"
        else:
            endpoint_suffix = 'icloud.com'

        self.HOME_ENDPOINT  = APPLE_SERVER_ENDPOINT['home'].replace('icloud.com', endpoint_suffix)
        self.SETUP_ENDPOINT = APPLE_SERVER_ENDPOINT['setup'].replace('icloud.com', endpoint_suffix)
        self.AUTH_ENDPOINT  = APPLE_SERVER_ENDPOINT['auth']

#---------------------------------------------------------------------------
    @property
    def is_AADevices_setup_complete(self):
        return (self.findme_url_root is not None)

#---------------------------------------------------------------------------
    @property
    def response_code(self):
        try:
            return self.iCloudSession.response_code
        except:
            return 404

#---------------------------------------------------------------------------
    @property
    def response_ok(self):
        return self.iCloudSession.response_ok

#---------------------------------------------------------------------------
    @property
    def response_code_desc(self):
        return self.code_description(self.response_code)

#----------------------------------------------------------------------------
    def code_description(self, code):
        return f"{HTTP_RESPONSE_CODES.get(code, 'Other Error')} ({code})"

    @property
    def srp_signin_wait_secs(self):
        '''
        Secs until the next Password SRP signin can be sent without the
        SRP_SIGNIN_MIN_INTERVAL_SECS wait (_wait_for_srp_signin_interval). 0 = now
        '''
        last_secs = Gb.srp_signin_complete_secs_by_apple_id.get(self.apple_id, 0)
        if last_secs == 0:
            return 0

        return max(0, SRP_SIGNIN_MIN_INTERVAL_SECS - secs_since(last_secs))

    @property
    def pw_signin_refused_desc(self):
        '''
        Why the Password Sign-in done to request an Auth Code failed. The password was
        already accepted (startup, Configure), so a 400/401 (-20101 'Check the account
        information') is Apple refusing the sign-in, not a wrong password (issue #763).
        '''
        code = self.response_code_pw
        service_error = f"/{self.srp_service_error}" if self.srp_service_error else ''

        if code in [400, 401, 401.1]:
            return f"Apple refused the Sign-in ({code}{service_error})"

        if self.is_pw_signin_locked:
            return (f"Apple Acct is Locked ({code}{service_error}), unlock it at "
                    f"https://iforgot.apple.com")

        return f"{HTTP_RESPONSE_CODES.get(code, 'Other Error')} ({code}{service_error})"

    @property
    def is_pw_signin_locked(self):
        '''
        The last Password Sign-in was refused because Apple locked the Apple Acct (403,
        serviceError -20209). srp_service_error is checked too: account_locked is reset
        from the dsInfo 'locked' item when the session is restored after the failed
        sign-in (_restore_session_after_failed_signin).
        '''
        return (self.response_code_pw == 403
                and (self.account_locked or self.srp_service_error == '-20209'))

#---------------------------------------------------------------------------
    @property
    def account_owner_apple_id(self):
        if self.name:
            return f"{self.name} ({self.apple_user})"

        return f"{self.apple_user6}"

    @property
    def apple_id_account_owner(self):
        if self.name:
            return f"{self.apple_user} ({self.name})"

        return f"{self.apple_user}"

    @property
    def account_owner(self):
        name = self.name or self.apple_user6
        return f"{name}"

    @property
    def account_owner_short(self):
        if len(self.account_owner) <= 26:
            return self.account_owner
        else:
            return f"{self.account_owner[:24]}…)"

    @property
    def account_owner_apple_id_short(self):
        if len(self.account_owner_apple_id) <= 26:
            return self.account_owner_apple_id
        else:
            return f"{self.account_owner_apple_id[:24]}…)"

    @property
    def apple_id_account_owner_short(self):
        if len(self.apple_id_account_owner) <= 16:
            return self.apple_id_account_owner
        else:
            return f"{self.apple_id_account_owner[:24]}…)"

    @property
    def apple_user_short(self):
        if len(self.apple_user) <= 19:
            return self.apple_user
        else:
            return f"{self.apple_user[:18]}…"

    @property
    def account_owner_link(self):
        name = self.name or self.apple_user6
        return f"{LINK}{name}"

    @property
    def auth_methods(self)-> list[{dict}]:
        '''
        return the auth_methods list
        '''
        return self.conf_apple_acct[CONF_AUTH_METHODS]

    @property
    def current_auth_method(self):
        '''
        return the current auth_method
            - 'push'
            - 'text_1', 'text_2'
            - 'hwkey'
        '''

        return self.conf_apple_acct[CONF_AUTH_METHODS][CURRENT]

    @property
    def current_auth_method_value(self):
        '''
        return the last auth_method and it's info vlaue
            - 'push' = ''
            - 'text_1' = '**66'
            - 'hwkey' = 'green, pink'
        '''
        return self.conf_apple_acct[CONF_AUTH_METHODS].get(self.current_auth_method, '')

    def auth_method_value(self, auth_method):
        '''
        return the last auth_method and it's info vlaue
            - 'push' = ''
            - 'text_1' = '**66'
            - 'hwkey' = 'green, pink'
        '''
        return self.conf_apple_acct[CONF_AUTH_METHODS].get(auth_method, '')

    @property
    def is_auth_method_PUSH(self):
        return self.current_auth_method == PUSH

    @property
    def is_auth_method_TEXT(self):
        return self.current_auth_method.startswith(TEXT)

    @property
    def is_auth_method_HWKEY(self):
        return self.current_auth_method == HWKEY

    def update_auth_method(self, auth_method):
        '''
        Update the Apple Acct auth method info, Force HWKEY is their are security keys
        '''
        self.conf_apple_acct[CONF_AUTH_METHODS][HWKEY] = self.hwkey_names
        self.conf_apple_acct[CONF_AUTH_METHODS][CURRENT] = \
                            HWKEY if self.hwkey_names != '' else \
                            auth_method

#----------------------------------------------------------------------------
    @property
    def primary_apple_account(self):
        '''
        The primary Apple account is the first apple_id in the iCloud3
        configuration file. It will not have the apple_id as the iCloud
        parameter (Gary-iPhone). A secondary Apple account will have it
        specified (lillian@email:Gare-iPlone)

        Return:
            True - This is the primary Apple Account' AppleAcct object
        '''
        return Gb.conf_apple_accounts[0][CONF_APPLE_ACCT] == self.apple_id

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#           HANDLE ACCOUNT AUTHENTICATION
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def authenticate(self, refresh_session=False, srp_wait=True):
        '''
        Authenticate the Apple Account. Only one authentication runs at a time for
        an apple_id. If one is already running in another thread, wait for it to
        finish and use its result instead of sending another login.
        (see AUTH_IN_PROGRESS_WAIT_SECS)
        '''
        auth_lock = _auth_lock(self.apple_id)

        # The RLock is reentrant, an authentication called from inside this
        # thread's authentication gets it right away
        if auth_lock.acquire(blocking=False) is False:
            started_secs = _auth_started_secs_by_apple_id.get(self.apple_id, 0)
            log_info_msg(   f"{self.apple_user}, Authentication already in progress "
                            f"(started {format_age(started_secs)}), "
                            f"Waiting for it to finish")

            if auth_lock.acquire(timeout=AUTH_IN_PROGRESS_WAIT_SECS):
                auth_lock.release()
                log_info_msg(   f"{self.apple_user}, Authentication in progress finished, "
                                f"Authenticated-{self.is_authenticated}")
            else:
                log_info_msg(   f"{self.apple_user}, Authentication in progress did not "
                                f"finish in {AUTH_IN_PROGRESS_WAIT_SECS} secs, "
                                f"Authentication not done")

            return self.is_authenticated

        is_outer_auth = self.apple_id not in _auth_started_secs_by_apple_id
        if is_outer_auth:
            _auth_started_secs_by_apple_id[self.apple_id] = time_now_secs()
        try:
            return self._authenticate(refresh_session=refresh_session, srp_wait=srp_wait)

        finally:
            if is_outer_auth:
                _auth_started_secs_by_apple_id.pop(self.apple_id, None)
            auth_lock.release()

#----------------------------------------------------------------------------
    @property
    def is_location_data_refused(self):
        '''
        The login worked but Apple refused the location requests (refreshClient 450)
        and no device data has been received. The devices could not be checked, they
        are not missing from the Apple Acct.
        '''
        return (self.findme_450_cnt > 0
                and is_empty(self.AADev_by_device_id))

#----------------------------------------------------------------------------
    def post_location_refused_alert(self, cleared=False):
        '''
        Apple accepted the login but keeps refusing the location requests (450). This is
        a network problem, not an Apple Acct or device configuration problem.
        (gkelly 12/03, Starlink, accountLogin took 1-2 mins, 450 loop for 56 mins)
        '''
        if cleared:
            self.location_refused_alert_posted = False
            post_event( f"{EVLOG_NOTICE}Apple Location Requests > {self.apple_user}, "
                        f"Working again after {self.findme_450_cnt} refused requests (Code-450)")
            return

        if self.location_refused_alert_posted:
            return
        self.location_refused_alert_posted = True

        login_time_msg = ''
        if self.login_request_secs >= 10:
            login_time_msg = (f"{CRLF_DOT}The last Apple Acct login request took "
                            f"{self.login_request_secs} secs (usually 1-2 secs)")

        post_alert( f"APPLE LOCATION REQUESTS REFUSED > {self.apple_user}, "
                    f"The Apple Acct login was successful but Apple refused the "
                    f"location requests (Code-450) {self.findme_450_cnt} times in a row"
                    f"{login_time_msg}"
                    f"{CRLF_DOT}This is usually caused by a slow or unstable Internet "
                    f"connection (Starlink, cellular, VPN), not by an Apple Acct or "
                    f"device configuration problem"
                    f"{CRLF_DOT}iCloud3 will keep retrying. Restart iCloud3 if it does "
                    f"not recover after the Internet connection is working normally")

#----------------------------------------------------------------------------
    def _authenticate(self, refresh_session=False, srp_wait=True):
        '''
        Handles authentication, and persists cookies so that
        subsequent logins will not cause additional e-mails from Apple.

        srp_wait:
            True  - Wait for SRP_SIGNIN_MIN_INTERVAL_SECS to pass if a Password SRP
                    signin was just done for this apple_id
            False - Skip the Password SRP signin instead of waiting (used when
                    called from the tracking loop, where a wait would hold it up)
        '''
        login_successful          = False
        self.login_auth_method    = ""
        self.login_successful_srp = None
        self.auth_failed_503      = False
        self.response_code_pw     = 0
        self.srp_signin_sent      = False

        # Do not reset is_reauth_needed flag on a reauthenticate session
        # It may have been set on first authentication
        if refresh_session is False:
            self.is_reauth_needed = False


        # self.is_reauth_needed = self._set_is_reauth_needed

        # Each auth method tried and its result, for the EvLog RawData Traffic msg
        auth_steps = []

        # Validate token - Consider authenticated if token is valid (POST=validate)
        if (refresh_session is False
                and self.session_data.get('session_token')
                and 'dsid' in self.params):
            self.login_auth_method = "ValidToken"
            login_successful = self._validate_token()
            auth_steps.append(f"Validate-{'OK' if login_successful else 'Fail'}")

            log_debug_msg(f"{self.apple_user}, {self.login_auth_method}, {login_successful=}")

        # Authenticate - Sign into Apple Account (POST=/signin)
        if login_successful is False:
            self.login_auth_method = "TrustToken"
            # No session token - _authenticate_with_token fails without an Apple request
            # (the Configure reauth screen clears it)
            has_token = bool(self.session_data.get("session_token"))
            login_successful = self._authenticate_with_token()
            auth_steps.append(f"Token-{'OK' if login_successful else 'Fail' if has_token else 'None'}")

            log_debug_msg(f"{self.apple_user}, {self.login_auth_method}, {login_successful=}")

        if login_successful is False:
            self.login_auth_method = 'Password'

            # Waiting for an Auth Code, the tracking loop's Password SRP was sent recently
            if self._is_reauth_needed_srp_too_soon(srp_wait):
                self._set_srp_return_error_code()
                auth_steps.append("Password-Skip")

            # The last Password signin failed, the keep alive login retry owns the next one
            elif self._is_login_failed_srp_paused(srp_wait):
                self._set_srp_return_error_code()
                auth_steps.append("Password-Paused")

            else:
                # The token was refused so a new password signin is needed. Drop the saved
                # idmsa signin session (it may be spent or stuck at 2FA). The first signin/init
                # then gets 400/-900007 along with a new session, and
                # authenticate_with_password_srp retries the init once with it.
                self.clear_srp_signin_session()
                login_successful = self.authenticate_with_password_srp(srp_wait=srp_wait)

                if login_successful is False:
                    self._set_srp_return_error_code()

                # Not sent - Skipped by the SRP signin interval check or failed before
                # the signin/init request
                auth_steps.append(  f"Password-"
                                    f"{'OK' if login_successful else 'Fail' if self.srp_signin_sent else 'Skip'}")

        #TESTCODE
        # login_successful = False

        # if login_successful is False:
        #     self.login_auth_method = 'Password'
        #     login_successful = self.authenticate_with_password()

        #     log_debug_msg(f"{self.apple_user}, {self.login_auth_method}, {login_successful=}")

        #     self.response_code_pw = self.response_code

            # The Auth with Token is necessary to fill in the findme_url
            # if login_successful:
            #     login_successful = self._authenticate_with_token()

            #     log_debug_msg(f"{self.apple_user}, {self.login_auth_method}/TrustToken, {login_successful=}")

        # Only re-evaluate the flag when the authentication actually completed.
        # _set_is_reauth_needed is derived from self.data, and after a failed
        # request self.data holds the error response (no 'dsInfo'), so it reads
        # back as False and the reauth screens lose the fact that a code is
        # still needed.

        if login_successful:
            self.is_reauth_needed = self._set_is_reauth_needed
            # A failed signin sets login_successful=False (_set_srp_return_error_code).
            # Set it back when a later reauth (refreshClient 450 -> authenticate) works or
            # the monitored acct refresh and the 450 retry still see the old failure
            self.login_successful = True

        self._update_token_pw(CONF_PASSWORD, encode_password(self.token_password))

        # self.list_cookies()

        time_between_password_auth = format_age(self.last_password_auth_secs)
        if instr(self.login_auth_method, 'Token'):
            self.token_auth_cnt += 1
            self.last_token_auth_secs = time_now_secs()
        # Only count a Password signin that was sent to Apple. One skipped by the
        # SRP interval checks or that failed before the signin/init is not counted.
        elif (instr(self.login_auth_method, 'Password')
                and self.srp_signin_sent):
            self.password_auth_cnt += 1
            self.last_password_auth_secs = time_now_secs()

            post_event( f"{EVLOG_NOTICE}Apple Acct {self.login_auth_method} Auth > {self.account_owner}, "
                        f"#{self.password_auth_cnt} ({time_between_password_auth}), "
                        f"{CRLF_DOT}Apple Time-{apple_server_time()}")

        self.is_authenticated = self.is_authenticated or login_successful
        if self.is_authenticated:
            self.setup_error(None)

        self.set_trust_token_expire_in_days()

        self.post_auth_rawdata(
                    f"{'Reauth' if refresh_session else 'Login'}, "
                    f"{RARROW.join(auth_steps).strip()}"
                    f"{', Need Code' if self.is_reauth_needed else ''}")

        return self.is_authenticated

#----------------------------------------------------------------------------
    def post_auth_rawdata(self, auth_msg):
        '''
        Post the authentication info msg in the EvLog RawData Traffic.
        The Apple request msgs only show the endpoint and response code. This shows the
        auth method that was used and its result.

            •• Auth.. > gco**1**21@, Reauth, Token-Fail → Password-OK, Need Code
        '''
        try:
            post_rawdata(self.apple_id, f"Auth.. > {self.apple_user}, {auth_msg}")
        except Exception as err:
            log_exception(err)

#----------------------------------------------------------------------------
    def _authenticate_with_token(self):
        '''Authenticate using session token. Return True if successful.'''
        try:
            log_info_msg(f"{self.apple_user}, Authenticate with TrustToken")
            post_greenbar_msg(f"Apple Acct > {self.apple_user}, Auth with TrustToken")

            if self.session_data.get("session_token"):
                self.account_country_code = self.session_data.get("account_country", "")
                login_data={"accountCountryCode": self.session_data.get("account_country"),
                            "dsWebAuthToken": self.session_data.get("session_token"),
                            "extended_login": True,
                            "trustToken": self.session_data.get("trust_token", ""),
                            "appName": "iCloud3"}
            else:
                # self.response_code = 421
                log_debug_msg(  f"{self.apple_user}, "
                                f"Authenticate with Token > Failed, Invalid Session Data")
                return False

        except Exception as err:
            log_exception(err)

        login_successful = self.log_into_account(login_data)

        return login_successful

#----------------------------------------------------------------------------
    def log_into_account(self, login_data):
        try:
            url = f"{self.SETUP_ENDPOINT}/accountLogin"

            self.data = icloud_io.post(self, url, params=self.params, data=login_data)

            self.response_code_pw = self.response_code
            self.auth_failed_503  = self.auth_failed_503 or self.response_code==503

            if self.data is None:
                log_debug_msg( f"{self.apple_user}, "
                                "Authenticate with Token > Failed, "
                                "No data received from Apple (icloud.com)")
                return False

            self._handle_accept_terms_of_use(login_data)

            if 'items' in self.data:
                if 'hsaTrustedBrowser' in self.data['items']:
                    self._update_token_pw('items', self.data['items'])
                else:
                    log_debug_msg(  f"{self.apple_user}, "
                            "Authenticate with Token > Failed, "
                            "Invalid 2fa hsaTrustedBrowser/hsaChallengeRequired Items")
                    return False

            if 'dsInfo' in self.data:
                if 'dsid' in self.data['dsInfo']:
                    self.params['dsid'] = self.dsid = str(self.data['dsInfo']['dsid'])
                    self._update_token_pw('dsid', self.dsid)

                if 'fullName' in self.data['dsInfo']:
                    self.name           = self.data['dsInfo']['fullName'].replace(' ', '')
                    self.account_name   = self.data['dsInfo']['fullName'].replace(' ', '')
                    self.account_locked = self.data['dsInfo']['locked']

            if 'webservices' in self.data:
                try:
                    if self.is_AADevices_setup_complete is False:
                        self.findme_url_root = self.data['webservices']['findme']['url']
                        self._update_token_pw('findme_url', self.findme_url_root)
                except:
                    pass

            elif (self.data.get('success', False) is False
                    or self.data.get('error', 1) == 1):
                return False

            self._update_token_pw_session_data()
            self.setup_error(None)

            # log_debug_msg( f"{self.apple_user}, Authenticate with Token > Successful")
            return True

        except AppleAcctAPIResponseException as err:
            log_debug_msg(  f"{self.apple_user}, "
                            f"Authenticate with Token > Token is not valid, "
                            f"Error-{err}, 2fa Needed-{self.is_reauth_needed}")
            return False

        except Exception as err:
            log_exception(err)

        return False

#----------------------------------------------------------------------------
    def authenticate_with_password_srp(self, apple_id=None, password=None, srp_wait=True):
        '''
        Sign into Apple account with password via Secure Remote Password Authentication

        Return:
            True - Successful login
            False - Invalid Password or other error
        '''
        self.login_successful_srp = False
        self.srp_service_error    = ''
        apple_id = apple_id if apple_id is not None else self.apple_id
        password = password if password is not None else self.password

        if self._wait_for_srp_signin_interval(apple_id, srp_wait) is False:
            return False

        log_info_msg(f"{self.apple_user}, Authenticate with PasswordSRP")
        post_greenbar_msg(f"Apple Acct > {self.apple_user}, Auth with PasswordSRP")

        log_info_msg(  f"{self.apple_user}, signin/init, Calculate and send private key")

        # Step 1: client generates private key a (stored in srp.User) and public key A, sends to server
        srp.rfc5054_enable()
        srp.no_username_in_x()

        try:
            # signin/init 400 with serviceError -900007 (cause undocumented). In every
            # case that recovered (prod 11/12 05:56, dev 11/12 16:15), the sequence was
            # Init 400 -> token accountLogin (421) -> Init 200. Repeating the init right
            # away, even with the new scnt/session id from the 400, failed again (dev
            # 11/13 17:23). So redo the token accountLogin first, then retry the init once.
            for init_attempt in range(2):
                SrpPW   = SrpPassword(password)
                SrpUser = srp.User(apple_id, SrpPW, hash_alg=srp.SHA256, ng_type=srp.NG_2048)
                _, A = SrpUser.start_authentication()
                A_bytes = base64.b64encode(A).decode()

                data = {'a': A_bytes}
                data = self._srp_icloud_io_signin_init(apple_id, data)

                if Gb.internet_error:
                    post_error_msg(f"{self.code_description(-4)} ({self.response_code})")
                    return False

                if (init_attempt == 0
                        and self.response_code == 400
                        and self._srp_service_error_code(data) == '-900007'):
                    log_info_msg(f"{self.apple_user}, signin/init, Code-400 (-900007), "
                                    f"Redo TrustToken accountLogin, then retry signin/init")
                    # Token accepted this time - logged in without SRP, so
                    # login_successful_srp stays False (it drives the 2fa logic)
                    if self._authenticate_with_token():
                        return True
                    continue
                break

            self.response_code_pw = self.response_code
            self.auth_failed_503  = self.auth_failed_503 or (self.response_code==503)

        except Exception as err:
            log_exception(err)
            self._set_srp_return_error_code()
            return False

        error_msg = ''
        if self.response_code in [403, 503, SIGNIN_CONN_REFUSED_CODE]:
            error_msg = self.code_description(self.response_code)
        elif 'salt' not in data:
            error_msg = self.code_description(-3)

        if error_msg:
            post_error_msg(f"Password SRP Error, {error_msg} ({self.response_code})")
            return False

#..........................................................................
        # Step 2: server sends salt, public key B and c to client
        salt       = base64.b64decode(data['salt'])
        b          = base64.b64decode(data['b'])
        c          = data['c']
        iterations = data['iteration']
        key_length = 32
        protocol   = data["protocol"]

        log_info_msg(  f"{self.apple_user}, Authenticating with PasswordSRP, "
                        "signin/complete, Server will verify Credentials")

#..........................................................................
        # Step 3: client generates session key M1 and M2 with salt and b, sends to server
        SrpPW.set_encrypt_info(salt, iterations, key_length, protocol)

        if Gb.internet_error:
            post_error_msg(f"{self.code_description(-4)} ({self.response_code})")
            return False

        if (SrpPW.salt is None
                or SrpPW.error_reason is not None):
            post_error_msg(f"Password SRP Error, {SrpPW.error_reason}")
            return False

        m1_srpusr = SrpUser.process_challenge(salt, b)
        m1        = base64.b64encode(m1_srpusr).decode()
        m2_srpusr = SrpUser.H_AMK
        m2        = base64.b64encode(m2_srpusr).decode()

        if m1 and m2:
            data = {"c": c, "m1": m1, "m2": m2}

        # TEST CODE - Issue #763, simulate signin/complete with trustTokens [] refused (401/-20101)
        if (TEST.SRP_COMPLETE_401_20101_USERNAME in (self.apple_id, self.apple_user)
                and is_empty(self.session_data.get('trust_token'))):
            TEST.SRP_COMPLETE_401_20101_USERNAME = None
            Gb.srp_signin_complete_secs_by_apple_id[apple_id] = time_now_secs()
            # response_code is a read-only property of iCloudSession.response_code
            self.iCloudSession.response_code = 401
            data = {'serviceErrors': [{'code': '-20101'}]}
            log_info_msg(f"{self.apple_user}, TEST > SRP_COMPLETE_401_20101_USERNAME, "
                            f"signin/complete not sent, Code-401 (-20101) simulated")
        else:
            data = self._srp_icloud_io_signin_complete(apple_id, data)

        if Gb.internet_error:
            post_error_msg(f"{self.code_description(-4)} ({self.response_code})")
            return False

        self.response_code_pw = self.response_code
        self.auth_failed_503  = self.auth_failed_503 or (self.response_code==503)

        # if upw_valid is False:
        if self.response_code not in [200, 409]:
            # icloud_io returns {} on an error response, the body is in iCloudSession.data
            self.srp_service_error = (self._srp_service_error_code(data or {})
                    or self._srp_service_error_code(getattr(self.iCloudSession, 'data', {}) or {}))
            self.setup_error(self.response_code)
            return False

        # The Auth with Token is necessary to fill in the findme_url
        self.login_successful_srp = True
        self.srp_upw_valid_secs = time_now_secs()
        token_login_successful = self._authenticate_with_token()
        token_login_code       = self.response_code
        self.get_trusted_devices()
        log_debug_msg(  f"{self.apple_user}, {self.login_auth_method}/TrustToken, "
                        f"SRP Signin-OK, AccountLogin-"
                        f"{'OK' if token_login_successful else 'Failed'} ({token_login_code})")
        return True

#............................................................................
    @staticmethod
    def _srp_service_error_code(data):
        '''
        Return Apple's first serviceErrors code ('-900007') from a response, or ''
        '''
        try:
            # Apple uses 'serviceErrors' or 'service_errors' (verify/trusteddevice/securitycode)
            service_errors = data.get('serviceErrors') or data.get('service_errors')
            return str(service_errors[0]['code'])
        except Exception:
            return ''

#............................................................................
    def _srp_icloud_io_signin_init(self, apple_id, data):
        '''
        Process the endpoint/signin/init request
        '''

        data.update({'protocols': ['s2k', 's2k_fo']})

        # A Password signin was sent, authenticate() counts it (password_auth_cnt)
        self.srp_signin_sent = True

        self.response_code_pw = self.response_code
        self.auth_failed_503  = self.auth_failed_503 or self.response_code==503

        return self._srp_icloud_io('init', apple_id, data)
#............................................................................
    def _srp_icloud_io_signin_complete(self, apple_id, data):
        '''
        Process the endpoint/signin/complete request
        '''

        params       = {"isRememberMeEnabled": "true"}
        trust_token  = self.session_data.get('trust_token')
        trust_tokens = [trust_token] if trust_token else []
        data.update({"rememberMe": True, "trustTokens": trust_tokens})

        # Record when the proof is sent, whatever Apple answers - a refused or
        # failed proof still counts against the next one
        Gb.srp_signin_complete_secs_by_apple_id[apple_id] = time_now_secs()

        return self._srp_icloud_io('complete', apple_id, data, params)

        self.response_code_pw = self.response_code
        self.auth_failed_503  = self.auth_failed_503 or self.response_code==503

#............................................................................
    def _is_reauth_needed_srp_too_soon(self, srp_wait):
        '''
        An Auth Code is needed and the tracking loop's reauth (srp_wait=False, Find My
        421/450/500) wants to send a Password SRP signin less than
        REAUTH_NEEDED_SRP_MIN_INTERVAL_SECS after the last one. Only the Auth Code clears
        is_reauth_needed, repeating the signin does not. The token login was already tried.

        Not checked for the startup login, Configure or the Auth Code screens (srp_wait=True).
        The rule ends when the code is entered (is_reauth_needed=False).

        Return:
            True  - Skip the Password SRP signin
            False - OK to send it
        '''
        if srp_wait or self.is_reauth_needed is False:
            return False

        last_secs = Gb.srp_signin_complete_secs_by_apple_id.get(self.apple_id, 0)
        if last_secs == 0 or secs_since(last_secs) >= REAUTH_NEEDED_SRP_MIN_INTERVAL_SECS:
            return False

        next_secs = last_secs + REAUTH_NEEDED_SRP_MIN_INTERVAL_SECS
        log_info_msg(   f"{self.apple_user}, Auth Code Needed, Password SRP Signin Skipped, "
                        f"Last Signin-{format_age(last_secs)}, Next-{secs_to_time(next_secs)}")

        # Post the Event Log msg once for each SRP signin, not on every 15-sec request
        if self.reauth_srp_skip_posted_secs != last_secs:
            self.reauth_srp_skip_posted_secs = last_secs
            post_event( f"Apple Acct > {self.account_owner}, Auth Code Needed, "
                        f"Password Signin Paused until {secs_to_time(next_secs)}, "
                        f"Enter the Auth Code to resume")

        return True

#............................................................................
    def _is_login_failed_srp_paused(self, srp_wait):
        '''
        The tracking loop's reauth (srp_wait=False, Find My 421/450/500) wants to send a
        Password SRP signin after the last one failed. Each tracked device refresh
        (15-sec old location retries, prefetch) ran another signin (gee**2**ry@ 12/11
        17:02, signin/init 503 42 times in 25 mins). _wait_for_srp_signin_interval did not
        stop it, its time is only set by a signin/complete and the 503 came on the init.

        Paused until keep_apple_accts_alive retries it (login_retry_secs, 1-2-4 hrs for a
        5xx) and at least APPLE_ACCT_SRP_RETRY_MIN_GAP_SECS after the last signin. The
        token login is still tried on every refresh.

        Not checked for the startup login, Configure or the Auth Code screens (srp_wait=True).

        Return:
            True  - Skip the Password SRP signin
            False - OK to send it
        '''
        if (srp_wait
                or self.login_successful is not False
                or self.last_password_auth_secs == 0):
            return False

        # Stopped (Configure > Stop Retrying Login) or waiting for the keep alive retry time
        retry_secs = self.login_retry_secs
        if (retry_secs >= 0
                and time_now_secs() >= retry_secs
                and secs_since(self.last_password_auth_secs) >= APPLE_ACCT_SRP_RETRY_MIN_GAP_SECS):
            return False

        log_info_msg(   f"{self.apple_user}, Login Failed, Password SRP Signin Paused, "
                        f"Last Signin-{format_age(self.last_password_auth_secs)}, "
                        f"RetryAt-{secs_to_time(retry_secs) if retry_secs > 0 else 'Stopped' if retry_secs < 0 else 'Pending'}")

        # Post the Event Log msg once for each failed signin, not on every 15-sec request
        if self.reauth_srp_skip_posted_secs != self.last_password_auth_secs:
            self.reauth_srp_skip_posted_secs = self.last_password_auth_secs
            post_event( f"Apple Acct > {self.account_owner}, Login Failed, "
                        f"Password Signin Paused until the next Login Retry")

        return True

#............................................................................
    def _wait_for_srp_signin_interval(self, apple_id, srp_wait=True):
        '''
        Keep two SRP signin/complete requests (M1 password proofs) for the same
        apple_id at least SRP_SIGNIN_MIN_INTERVAL_SECS apart. Apple refuses a second
        proof sent seconds after the first with a 503.

        This is checked before the signin/init so the init/complete pair is not
        split by the wait. It runs in an executor thread (the SRP requests use the
        blocking requests library), so sleeping does not block the Event Loop.

        Return:
            True  - OK to start the SRP signin (after waiting if needed)
            False - Too soon and srp_wait=False, do not start the SRP signin
        '''
        # Test - Act as if a signin/complete was just sent, done once
        if (TEST.SRP_SIGNIN_INTERVAL_USERNAME
                and TEST.SRP_SIGNIN_INTERVAL_USERNAME == self.apple_user):
            TEST.SRP_SIGNIN_INTERVAL_USERNAME = None
            Gb.srp_signin_complete_secs_by_apple_id[apple_id] = time_now_secs()
            log_info_msg(f"{self.apple_user}, TEST > SRP_SIGNIN_INTERVAL_USERNAME")

        last_secs = Gb.srp_signin_complete_secs_by_apple_id.get(apple_id, 0)
        wait_secs = SRP_SIGNIN_MIN_INTERVAL_SECS - secs_since(last_secs)

        if last_secs == 0 or wait_secs <= 0:
            return True

        if srp_wait is False:
            post_event( f"Apple Acct > {self.account_owner}, Password SRP Signin Skipped, "
                        f"Last Signin-{secs_since(last_secs)} secs ago "
                        f"(Min Interval-{SRP_SIGNIN_MIN_INTERVAL_SECS} secs)")
            return False

        post_event( f"Apple Acct > {self.account_owner}, Password SRP Signin Delayed "
                    f"{wait_secs} secs, Last Signin-{secs_since(last_secs)} secs ago "
                    f"(Min Interval-{SRP_SIGNIN_MIN_INTERVAL_SECS} secs)")
        post_greenbar_msg(f"Apple Acct > {self.apple_user}, Waiting {wait_secs} secs to sign in")
        sleep(wait_secs)

        return True

#............................................................................
    def _srp_icloud_io(self, url_suffix, apple_id, data, params=None):

        url     = f"{self.AUTH_ENDPOINT}/signin/{url_suffix}"
        headers = self.get_auth_headers()
        headers["Accept"] = "application/json, text/javascript"
        data.update({"accountName": apple_id})

        try:
            data = icloud_io.post(self, url, json=data, headers=headers)

            self.response_code_pw = self.response_code
            self.auth_failed_503  = self.auth_failed_503 or self.response_code==503
            return data

        except AppleAcctAPIResponseException as err:
            pass
        except Exception as err:
            log_exception(err)

#............................................................................
    def validate_upw_via_srp(self, apple_id=None, password=None):
        '''
        Lightweight Username/Password validation using the SRP signin/init and
        signin/complete exchange. This verifies the credentials with the Apple
        server without completing a full login (no trust-token auth and no
        device data refresh).

        Apple deprecated the old Basic-auth 'setup/authenticate/{apple_id}' url
        (it now always returns 401 regardless of the credentials), so SRP is the
        supported way to check that a apple_id/password is valid.

        Return:
            True  - Response 200 (signed in) or 409 (valid, 2FA/HSA2 required)
            False - Invalid Username/Password or other error
        '''
        apple_id = apple_id if apple_id is not None else self.apple_id
        password = password if password is not None else self.password

        log_info_msg(f"{self.apple_user}, Validate Username/Password via SRP")

        # A 503 on signin/init means the apple_id is invalid. A 503 on signin/complete
        # is Apple refusing (throttling) the signin, the apple_id/password may be valid.
        self.srp_signin_init_503 = False

        self._wait_for_srp_signin_interval(apple_id)

        # Step 1: client generates private key a and public key A, sends A to
        # the server via signin/init.
        srp.rfc5054_enable()
        srp.no_username_in_x()

        try:
            # signin/init 400 with serviceError -900007 - Apple rejected the request
            # before the password was checked. The 400 response gives the session a new
            # scnt/session_id (kept in session_data, the aasp cookie in the transient
            # cookie jar). Retry the init once with them (recovered this way on 11/13 18:33).
            # The login's TrustToken accountLogin recovery can not be used here, a
            # validate-only AppleAcct has no session token.
            for init_attempt in range(2):
                SrpPW   = SrpPassword(password)
                SrpUser = srp.User(apple_id, SrpPW, hash_alg=srp.SHA256, ng_type=srp.NG_2048)
                _, A    = SrpUser.start_authentication()

                # TEST CODE - Simulate a signin/init 400 (-900007), the retry is the real init
                if (init_attempt == 0
                        and TEST.SRP_INIT_400_USERNAME in (self.apple_id, self.apple_user)):
                    TEST.SRP_INIT_400_USERNAME = None
                    # response_code is a read-only property of iCloudSession.response_code
                    self.iCloudSession.response_code = 400
                    data = {'serviceErrors': [{'code': '-900007'}]}
                    log_info_msg(f"{self.apple_user}, TEST > SRP_INIT_400_USERNAME, "
                                    f"signin/init not sent, Code-400 (-900007) simulated")
                else:
                    data = self._srp_icloud_io_signin_init(apple_id, {'a': base64.b64encode(A).decode()})

                if (init_attempt == 0
                        and Gb.internet_error is False
                        and self.response_code == 400
                        and self._srp_service_error_code(data) == '-900007'):
                    log_info_msg(f"{self.apple_user}, Validate Username/Password, "
                                    f"signin/init, Code-400 (-900007), Retry signin/init")
                    continue
                break

        except Exception as err:
            log_exception(err)
            self._set_srp_return_error_code()
            return False

        if (self.response_code in [401, 401.1]
                or Gb.internet_error
                or is_empty(data)
                or 'salt' not in data):
            self.srp_signin_init_503 = (self.response_code == 503)
            return False

        # Step 2/3: server returns salt/b/c; client computes the M1/M2 proof and
        # sends it via signin/complete. The server validates the proof - the
        # password itself is never transmitted.
        try:
            salt = base64.b64decode(data['salt'])
            b    = base64.b64decode(data['b'])
            SrpPW.set_encrypt_info(salt, data['iteration'], 32, data['protocol'])

            if (SrpPW.salt is None
                    or SrpPW.error_reason is not None):
                self._set_srp_return_error_code()
                return False

            m1 = base64.b64encode(SrpUser.process_challenge(salt, b)).decode()
            m2 = base64.b64encode(SrpUser.H_AMK).decode()

            self._srp_icloud_io_signin_complete(apple_id, {"c": data['c'], "m1": m1, "m2": m2})

        except Exception as err:
            log_exception(err)
            self._set_srp_return_error_code()
            return False

        # 200 = valid & signed in, 409 = valid but 2FA/HSA2 verification required
        self.response_code_pw = self.response_code
        self.auth_failed_503  = self.auth_failed_503 or self.response_code==503

        return self.response_code in [200, 409]

#----------------------------------------------------------------------------
    def apple_id_exists_via_srp_init(self, apple_id=None):
        '''
        Check if the apple_id is an Apple Account using only the SRP signin/init request.
        The password is not used, the public key A sent to Apple is calculated from a
        random private key. The signin/complete (the password proof) is not sent.

        This is not documented by Apple. Its signin/init answer has been:
            - 200 with the salt - The apple_id exists
            - 503               - The apple_id does not exist. A 503 on signin/complete
                                  is throttling, it may also be possible here.

        Return:
            True  - The apple_id exists
            False - The apple_id does not exist (503)
            None  - Unknown (internet error, other response)
        '''
        apple_id = apple_id if apple_id is not None else self.apple_id

        log_info_msg(f"{apple_user(apple_id)}, Check Apple Acct exists via SRP signin/init")

        srp.rfc5054_enable()
        srp.no_username_in_x()

        try:
            SrpPW   = SrpPassword('apple_id_exists_check')
            SrpUser = srp.User(apple_id, SrpPW, hash_alg=srp.SHA256, ng_type=srp.NG_2048)
            _, A    = SrpUser.start_authentication()

            data = self._srp_icloud_io_signin_init(apple_id, {'a': base64.b64encode(A).decode()})

        except Exception as err:
            log_exception(err)
            return None

        if Gb.internet_error:
            return None
        if isinstance(data, dict) and 'salt' in data:
            return True
        if self.response_code == 503:
            return False

        return None

#----------------------------------------------------------------------------
    def _set_srp_return_error_code(self):
        self.login_successful     = False
        self.login_successful_srp = False
        self.response_code_pw     = self.response_code
        self.auth_failed_503      = self.auth_failed_503 or (self.response_code==503)

#----------------------------------------------------------------------------
    def setup_error(self, code=None, reason=None):

        if code is None or code == 200:
            Gb.AppleAcct_error_by_apple_id.pop(self.apple_id, None)
            self.error_codes  = ''
            self.error_reason = ''
            self.error_secs   = 0
            self.error_next_retry_secs = 0
            self.error_retry_cnt = 0
            return

        reason = self.code_description(code) if reason is None else f"{reason} ({code})"

        if self.apple_id not in Gb.AppleAcct_error_by_apple_id:
            # v7.3-Commented out so logging into apple accts with 503 errors will not be retried
            # Gb.AppleAcct_error_by_apple_id[self.apple_id] = self

            self.error_codes  = f", {code}"
            self.error_reason = reason
            self.error_secs   = time_now_secs()

        elif instr(self.error_reason, reason) is False:
            self.error_codes  += f", {code}"
            self.error_reason += reason

        # Set retry at next 5-min + 10-mins
        if (code in [503]
                and self.error_next_retry_secs == 0):
            self.error_next_retry_secs = next_min_mark_secs(5, 10)

#----------------------------------------------------------------------------
    @property
    def trust_token_expire_date_time(self):
        cookie_info = self.iCloudSession.cookies.get_trust_cookie_info()
        return f"{cookie_info['expire_date_time']}, ({cookie_info['expire_in_text']})"

#----------------------------------------------------------------------------
    def set_trust_token_expire_in_days(self):
        '''
        At 1:15am during the end-of-day processing,  update the trust_token_expire_in_days
        value from the X-APPLE-WEBAUTH-HSA-TRUST cookie. When this reached 45-days,
        reauthenticatta the Apple acct which creates a new cookie that expires in 90-days.
        This should eliminate the need of the user getting the popup window that
        with a new code.

        This is run in authentication() and icloud_main.timer_tasks_midnight()
        '''
        if (self.login_auth_method != "TrustToken"
                or Gb.is_icloud3_startup_inprocess):
            self.list_cookies()
        else:
            self.list_cookies(TRUST_COOKIE_NAME)

        if self.is_reauth_needed:
            self.trust_token_expire_in_days = -1
            return

        self.trust_token_expire_in_days = self.iCloudSession.cookies.expire_in_days()

        return self.trust_token_expire_in_days

#--------------------------------------------------------------------
    def _validate_token(self):
        '''Checks if the current access token is still valid.'''

        log_info_msg(f"{self.apple_user}, Validate Token")

        url = f"{self.SETUP_ENDPOINT}/validate"
        data = "null"

        try:
            self.data = icloud_io.post(self, url, data=data)

            self.is_reauth_needed = self._set_is_reauth_needed

            log_debug_msg(  f"{self.apple_user}, "
                            f"Session Token valid, "
                            f"2fa Needed-{self.is_reauth_needed}")

            return not self.is_reauth_needed

        except AppleAcctAPIResponseException as err:
            log_debug_msg(  f"{self.apple_user}, "
                            f"Session Token is not valid, "
                            f"2fa Needed-{self.is_reauth_needed}, "
                            f"Error-{err}")

        except Exception as err:
            log_debug_msg(  f"{self.apple_user}, "
                            f"Error encountered validating token > "
                            f"Error, {err}")
            log_exception(err)

        return False

#----------------------------------------------------------------------------
    def is_session_still_trusted(self):
        '''
        Determine if the current session is still valid for SMS 2FA
        without triggering a push notification or making an auth attempt.

        Returns:
            True  - Session appears valid, safe to send SMS
            False - Session is expired, full re-auth needed
        '''
        # Check 1: scnt must be present — it's the idmsa session key
        # Without it, ALL /appleauth/auth/* endpoints will fail
        if not self.session_data.get('scnt'):
            log_debug_msg(f"{self.apple_user}, is_sms_session_valid > "
                        f"EXPIRED: scnt missing from session_data")
            return False

        # Check 2: session_id must be present
        if not self.session_data.get('session_id'):
            log_debug_msg(f"{self.apple_user}, is_sms_session_valid > "
                        f"EXPIRED: session_id missing from session_data")
            return False

        return True

#----------------------------------------------------------------------------
    @property
    def is_2fa_challenge_session_live(self):
        '''
        Determine if the idmsa signin session opened by the last SRP password
        sign-in is still sitting at the 2FA challenge (409) and can be reused
        to request another Text authentication code.

        Apple fans out the trusted-device push popup when the CHALLENGE is
        created (the signin/complete that answers 409), not when a code is
        requested. Asking for a text code against an existing challenge sends
        the SMS without lighting up every device on the account again, so this
        is checked before falling back to untrust_session_and_authenticate.

        Returns:
            True  - Reuse the challenge, request the text code directly
            False - No usable challenge, a new password sign-in is needed
        '''
        # The challenge is spent when the code was accepted (validate_2fa_text_code,
        # validate_2fa_push_popup_window_code). The signin session values and
        # srp_upw_valid_secs are not reset then, a code requested against it is sent and
        # accepted without the session being untrusted.
        if self.is_reauth_needed is False:
            return False

        if self.login_successful_srp is not True:
            return False

        if self.is_session_still_trusted() is False:
            return False

        return secs_since(self.srp_upw_valid_secs) < SRP_2FA_CHALLENGE_MAX_AGE_SECS

#----------------------------------------------------------------------------
    def get_auth_headers(self, overrides=None):

        headers = HEADERS.copy()
        headers["X-Apple-OAuth-State"] = self.client_id
        # Apple refuses signin/init with a 503 when this header is missing (since
        # 12/11/2026). It has the same value as X-Apple-OAuth-State (PR #756, Issue #755)
        headers["X-Apple-Frame-Id"] = self.client_id

        if self.session_data.get("scnt"):
            self.scnt = self.session_data.get("scnt") or self.token_pw_data.get("scnt")
            headers["scnt"] = self.scnt
        if self.session_data.get("session_id"):
            self.session_id = self.session_data.get("session_id") or self.token_pw_data.get("session_id")
            headers["X-Apple-ID-Session-Id"] = self.session_id

        if overrides:
            headers.update(overrides)
        return headers

#----------------------------------------------------------------------------
    def get_trusted_devices(self):
        '''
        Read the HSA2 trusted phone numbers and the registered hardware-key
        names. Both are returned in the body of a SINGLE /appleauth/auth GET,
        and only while the idmsa session is in the 2FA-pending state created by
        a fresh SRP password sign-in (the TrustToken path returns 401).

        Apple returns the full body (phoneNumberVerification + keyNames) only on
        the FIRST read of this endpoint - a second GET comes back empty. So the
        body is fetched once here and shared with both extractors; letting each
        function do its own GET returns nothing to whichever runs second.

        (The legacy setup/ws/1/listDevices endpoint is no longer used - it
        returns {'devices': []} for 2FA/HSA2 accounts.)
        '''
        auth_data = None
        if self.login_successful_srp:
            try:
                auth_data = icloud_io.get(self, self.AUTH_ENDPOINT,
                                            headers=self.get_auth_headers())
                if self.response_code != 200:
                    auth_data = None

            except Exception as err:
                log_exception(err)
                auth_data = None

        if auth_data:
            self.get_text_message_phone_numbers(auth_data)
            self.get_hwkey_names(auth_data)

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#            HANDLE ACCEPTING TERMS OF USE
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def _handle_accept_terms_of_use(self, login_data):
        """Handle accepting updated terms of use"""

        self.terms_of_use_update_needed = self.data.get('termsUpdateNeeded', False)
        if self.terms_of_use_update_needed is False:
            return

        if self.terms_of_use_accepted is False:
            post_alert(f"{self.apple_user} > "
                        "Apple Acct > Accept `Terms of Use` is needed "
                        "(Authenticate Apple Account Sign-in)")
            return False

        url    = f"{self.SETUP_ENDPOINT}/getTerms"
        json   = {"locale": self.data.get("dsInfo", {}).get("languageCode", "en_US")}

        data = icloud_io.post(self, url, params=self.params, data=login_data, json=json)
        if data == {}:
            return

        # Terms version in Sept25 with iOS26 is 628201
        terms_info = data
        version    = terms_info.get("iCloudTerms", {}).get("version")
        if version is None:
            self._handle_accept_terms_of_use_error("Could not get terms version")
            return False

        url    = f"{self.SETUP_ENDPOINT}/repairDone"
        json   = {"acceptedICloudTerms": version}

        data = icloud_io.get(self, url, params=self.params, json=json)

        url = f"{self.SETUP_ENDPOINT}/accountLogin"

        self.data = icloud_io.post(self, url, params=self.params, data=login_data)

        if self.data:
            self.terms_of_use_update_needed = False

#----------------------------------------------------------------------------
    def _handle_accept_terms_of_use_error(self, error_msg):
        log_error_msg(error_msg)


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#            SETUP SESSION FOR THIS APPLE ACCOUNT
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def _use_srp_signin_token_info(self):
        '''
        Adopt the signin session token that the apple_id/password validation just
        earned (ValidateAppleAcctUPW._save_srp_signin_token_info).

        The validation verifies the password with its own SRP
        signin/init+complete and Apple answers 409 - credentials valid, 2FA
        required - returning an X-Apple-Session-Token with it. Adopting that
        token lets authenticate() succeed at _authenticate_with_token and go
        straight to accountLogin. Without it the login posts a SECOND M1
        password proof to signin/complete seconds after the validation's, and
        Apple refuses that with a 503.

        Only the session token and account country are taken - never session_id
        or scnt, which identify the validation's idmsa signin session.

        The token replaces a session_token loaded from the .session file. It was
        earned seconds ago by a live SRP check, the file's token may be from before
        the account was deleted/re-added or its password was changed. Using the stale
        one fails accountLogin (421) and the login falls back to a second SRP signin
        that waits out SRP_SIGNIN_MIN_INTERVAL_SECS.
        '''
        if self.validate_aa_upw:
            return

        try:
            token_info = Gb.srp_token_info_by_apple_id.pop(self.apple_id, None)

            # Nothing to adopt
            if (token_info is None
                    or is_empty(token_info.get('session_token'))):
                return

            if secs_since(token_info.get('secs', 0)) > SRP_SIGNIN_TOKEN_INFO_MAX_AGE_SECS:
                log_debug_msg(  f"{self.apple_user}, Discarded the stale Username/Password "
                                f"session token")
                return

            if self.session_data.get('session_token'):
                token_msg = 'Replaced the Session File token with'
            else:
                token_msg = 'Using'

            self.srp_upw_valid_secs = token_info['secs']
            self.session_data['session_token'] = token_info['session_token']
            if token_info.get('account_country'):
                self.session_data['account_country'] = token_info['account_country']

            log_debug_msg(  f"{self.apple_user}, {token_msg} the "
                            f"Username/Password validation session token")

        except Exception as err:
            log_exception(err)

#----------------------------------------------------------------------------
    def _read_session_data(self):
        '''
        Read the session file into session_data.

        Credential validation is stateless - it needs a signin session Apple has
        never seen before, so a validate-only AppleAcct carries nothing in from
        the file except the trust token. Keeping the trust token lets an account
        that is already trusted answer the signin/complete with a 200 instead of
        being pushed into the 2FA-pending state (409) on every validation; the
        signin session identifiers (session_id, scnt) and the session token are
        exactly what must NOT be reused - see AppleAcctManager.get_auth_headers
        and clear_srp_signin_session.
        '''
        session_data = file_io.read_json_file(self.session_filename)

        if self.validate_aa_upw is False:
            return session_data

        trust_token = session_data.get('trust_token')

        return {'trust_token': trust_token} if trust_token else {}

#----------------------------------------------------------------------------
    def _setup_iCloudSession(self):
        '''
        Set up the password_filter, cookies and session files
        '''

        # If password was changed, delete the session file to generate a new 6-digit
        # Authentication code from Apple when the new session is created.
        #
        # A validate-only AppleAcct shares all three files with the real AppleAcct
        # for this apple_id. It still READS the .tpw file (the password saved there
        # drives the no-request Method-0 check in ValidateAppleAcctUPW), but it must
        # never create, modify or delete any of them - deleting the real session
        # here would discard a working session before the new password has even
        # been verified.
        self.read_token_pw_file()

        self._update_token_pw(CONF_APPLE_ACCT, self.apple_id)
        if (self.validate_aa_upw is False
                and self.password != self.token_password):
            file_io.delete_file(self.session_filename)

        try:
            self.session_data = {}
            self.session_data = self._read_session_data()

            # If this apple_id is being opened again with another password, a new AppleAcct
            # object is being created to verify the apple_id/password are correct. Get some
            # token and url values from the original AppleAcct instance in case an asap specific
            # password is being used for this instance.
            #
            # Skipped for a validate-only AppleAcct - copying the live AppleAcct's
            # session_data would put the signin session identifiers straight back
            # into the session that _read_session_data just kept them out of.
            if (self.validate_aa_upw is False
                    and self.is_AADevices_setup_complete is False
                    and self.apple_id in Gb.AppleAcct_by_apple_id):
                _AppleAcct = Gb.AppleAcct_by_apple_id[self.apple_id]
                if _AppleAcct.findme_url_root:
                    self.findme_url_root = _AppleAcct.findme_url_root
                    self._update_token_pw('findme_url', self.findme_url_root)

                self.session_data  = _AppleAcct.session_data.copy()

            self._update_token_pw_session_data()

        except Exception as err:
            log_exception(err)
            log_info_msg(   f"{self.apple_user}, "
                            f"Session file does not exist ({self.session_filename})")

        self._use_srp_signin_token_info()

        if 'client_id' in self.token_pw_data:
            self.client_id = self.token_pw_data['client_id']
        if 'client_id' in self.session_data:
            self.client_id = self.session_data['client_id']
        else:
            self.session_data['client_id'] = self.client_id
        self._update_token_pw('client_id', self.client_id)

        self.iCloudSession = icloud_io.new_session(self)

        if self.validate_aa_upw:
            # Bind the cookie jar to no file at all - PyiCloudCookieJar.load() and
            # .save() are both no-ops without a filename. The signin cookies
            # (notably 'aasp', which IS the idmsa signin session id) are then
            # neither inherited from nor written back to the real AppleAcct's
            # cookie file, so a validation cannot collide with a login.
            self.iCloudSession.cookies = PyiCloudCookieJar(filename=None)
            log_debug_msg(  f"{self.apple_user}, Validate Username/Password, "
                            f"Using a transient cookie jar (nothing persisted)")
            return

        success = self.load_cookies(self.cookies_filename)
        if success:
            log_debug_msg(  f"{self.apple_user}, "
                            f"Loaded Cookies File ({self.cookies_filename_short})")

        else:
            log_warning_msg(f"{self.apple_user}, "
                            f"Load Cookies File Failed ({self.cookies_filename_short})")

#--------------------------------------------------------------------
    def load_cookies(self, cookies_filename):
        self.iCloudSession.cookies = PyiCloudCookieJar(filename=cookies_filename)

        # Added .cookies to filename, rename old file (v3.3.3.1)
        old_cookies_filename = cookies_filename.replace('.cookies', '')
        file_io.rename_file(old_cookies_filename, cookies_filename)

        if path.exists(cookies_filename):
            try:
                cast(PyiCloudCookieJar, self.iCloudSession.cookies).load()

            except (OSError, ValueError) as err:
                log_warning_msg(f"{self.apple_user}, "
                                f"Failed to load cookies {cookies_filename}, "
                                f"Starting without persisted cookies",
                                f"{err}")
                cast(PyiCloudCookieJar, self.iCloudSession.cookies).clear()
                return False

        return True

#----------------------------------------------------------------------------
    def list_cookies(self, selected_cookie=None):
        if Gb.is_log_level_debug is False:
            return

        try:
            self.iCloudSession.cookies.list(selected_cookie)
        except:
            (f"\n⠂  ❗ _.Cookie.file-{self.cookies_filename}, None")

#----------------------------------------------------------------------------
    def delete_cookie_and_session_files(self):

        file_io.delete_file(self.cookies_filename)
        file_io.delete_file(self.session_filename)

        self.iCloudSession.cookies.clear()
        self.iCloudSession.cookies.save()

        dict_del(self.token_pw_data, 'session_id')
        dict_del(self.token_pw_data, 'session_token')

#----------------------------------------------------------------------------
    def delete_trust_cookie(self):
        '''
        Delete the X-APPLE-WEBAUTH-HSA-TRUST cookie to cause Apple to display the
        Push Notification Authentication Code window.

        But, If Text-1 Device phone number has not been set up, it means the
        X-APPLE-WEBAUTH-HSA-LOGIN cookie was never created by the PasswordSrp
        authentication routine. To force this to happen, all cookies and session
        files must be deleted so they will be recreated.
        '''
        if self.auth_methods.get(TEXT_1, '') == '':
            self.delete_cookie_and_session_files()
        else:
            self.iCloudSession.cookies.delete('X-APPLE-WEBAUTH-HSA-TRUST')
            self.iCloudSession.cookies.save()

#----------------------------------------------------------------------------
    '''
    The token password file stores the encoded password associated with the session
    token. It is used to see if the user is changing the apple_id's password. It so,
    the session and it's token must be deleted to create a session token and cause a
    2fa Authentication. It this is not done, the user will be logged into the session
    without checking the password and a password change will not be handled until the
    token wxpires.
    '''
    def read_token_pw_file(self):
        try:
            self.token_password = ''
            self.token_pw_data = file_io.read_json_file(self.tokenpw_filename)

            if self.apple_id not in self.token_pw_data:
                self.token_pw_data[CONF_APPLE_ACCT] = self.apple_id

            self.token_password = decode_password(self.token_pw_data[CONF_PASSWORD])

        except:
            self.token_password = self.password

        return self.token_pw_data

#----------------------------------------------------------------------------
    def _update_token_pw_session_data(self):

        # _write_token_pw_file is called directly here, so the validate_aa_upw
        # test done by _update_token_pw has to be repeated - a validate-only
        # AppleAcct shares the .tpw file with the real one for this apple_id
        if self.validate_aa_upw:
            return

        self.token_pw_data.update(self.session_data)
        self._write_token_pw_file()

#----------------------------------------------------------------------------
    def _update_token_pw(self, item_key, source_data):
        if item_key in ['trusted_phone_data', 'hwkey']:
            pass
        elif self.validate_aa_upw:
            return

        try:
            new_value = source_data.get(item_key) if type(source_data) is dict else \
                        source_data

            # if True is True or isnot_empty(new_value):
            if self.token_pw_data.get(item_key) != new_value:
                self.token_pw_data[item_key] = new_value
                self._write_token_pw_file()

        except Exception as err:
            log_exception(err)
            pass

#...................................................
    def _write_token_pw_file(self):

        self.token_password = self.password

        try:
            file_io.save_json_file(self.tokenpw_filename, self.token_pw_data)

        except Exception as err:
            # log_exception(err)
            log_warning_msg(f"Apple Acct > {self.account_owner}, "
                            f"Failed to update tokenpw file {self.tokenpw_filename}")

#----------------------------------------------------------------------------
    def make_cookie_filename_base_from_apple_id(self, apple_id=None):
        if apple_id is None:
            apple_id = self.apple_id
        return "".join([c for c in apple_id if match(r"\w", c)])

    @property
    def cookies_filename(self):
        '''Get path for cookie file'''
        return path.join(self.cookie_directory, f"{self.cookie_filename_base}.cookies")

    @property
    def cookies_filename_short(self):
        '''Get path for cookie file'''
        return f"{self.cookie_filename_base}.cookies"

    @property
    def session_filename(self):
        '''Get path for session data file'''
        return path.join(self.cookie_directory, f"{self.cookie_filename_base}.session")

    @property
    def session_filename_short(self):
        '''Get path for session data file'''
        return  f"{self.cookie_filename_base}.session"

    @property
    def tokenpw_filename(self):
        '''
        Token Password - This file stores the apple_id's password associated with the session
        token and is used to determine if the password has changed and the session needs to be reset
        '''
        return path.join(self.cookie_directory, f"{self.cookie_filename_base}.tpw")

    @property
    def tokenpw_filename_short(self):
        '''
        Token Password - This file stores the apple_id's password associated with the session
        token and is used to determine if the password has changed and the session needs to be reset
        '''
        return  f"{self.cookie_filename_base}.tpw"

    @property
    def authentication_method(self):
        return self.current_auth_method

    @property
    def login_failed(self):
        return (self.apple_id in Gb.AppleAcct_error_by_apple_id)

    @property
    def _check_2sa_needed(self):
        '''Returns True if two-step authentication is required.'''
        try:
            _is_reauth_needed = (self.data.get("dsInfo", {}).get("hsaVersion", 0) >= 1
                                    and (self.is_challenge_required or self.is_trusted_browser is False))

            return _is_reauth_needed

        except AttributeError:
            return False
        except:
            return False

    @property
    def _set_is_reauth_needed(self):
        '''
        Returns True if two-factor authentication is required. This is determined by the
        data["hsaChallengeRequired"] value.

        If it is needed, the 'is_reauth_needed_secs' is set to the current time.
        '''
        # if self.is_reauth_needed:
        #     return True

        try:
            _is_reauth_needed = (self.data.get("dsInfo", {}).get("hsaVersion", 0) == 2
                                    and (self.is_challenge_required or self.is_trusted_browser is False))
        except AttributeError:
            return False
        except Exception as err:
            log_exception(err)
            return False

        if _is_reauth_needed is False:
            self.is_reauth_needed_secs = 0
        else:
            if self.is_reauth_needed_secs == 0:
                self.is_reauth_needed_secs = time_now_secs()

            log_debug_msg(  f"{self.apple_user}, "
                            f"NEEDS-2FA, "
                            f"ChallengeRequired-{self.is_challenge_required}, "
                            f"TrustedBrowser-{self.is_trusted_browser}")
        return _is_reauth_needed

    @property
    def is_challenge_required(self):
        '''Returns True if the challenge code is needed.'''
        return self.data.get("hsaChallengeRequired", False)

    @property
    def is_trusted_browser(self):
        '''Returns True if the session is trusted.'''
        return self.data.get("hsaTrustedBrowser", False)

    @property
    def aadevice_dnames(self):
        aadevice_dnames = [aadevice_dname
                    for aadevice_dname in self.device_id_by_aadev_dname.keys()]
        aadevice_dnames.sort()

        return aadevice_dnames

#----------------------------------------------------------------------------
    def update_token_pw_valid_reauth_data(self):
        '''
        The Apple acct needs to be reauthenticated about every 90-days. Keep track of
        the last time this was done and use it as a basis
        '''

        self._update_token_pw('valid_reauth_method', self.current_auth_method)
        self._update_token_pw('valid_reauth_secs', time_now_secs())

#--------------------------------------------------------------------
    def issue_reauth_in_days_alert_msg(self, evlog_msg=False):
        '''
        Check to see if an Apple acct is approaching  it's
        reauthentication date. if it is,  issue an alert warning message
        '''
        reauth_in_days, reauth_msg = \
                self.get_next_reauth_in_days_info_msg(APPLE_ACCT_ALERT_MSG_REAUTH_DAYS)
        if (self.is_reauth_needed is False
                and reauth_in_days <= 10
                and reauth_msg is not None):
            alert_msg = (f"AppleAcct {reauth_msg}")
            update_alert_sensor(Source=self, error='reauth_warning',
                                alert_msg=f"{self.apple_user} > {alert_msg}")

            # if evlog_msg:
            return reauth_msg
#----------------------------------------------------------------------------
    def get_next_reauth_in_days_info_msg(self, in_days_filter=None):
        '''
        Get the number of days until the next reauthentication. If that value
        is in the 'in_days_filter', return the number of days and a message
        that can be posted to toe event log.

        in_days_filter:
            - list of days to display the message = [10, 20, 30]
            - a single day = 8
            - a range of days = -5 (display every day between 5 --> 0)

        return:
            - [number of days, days message] = [10, 'reauth in ~10 days']
            - [0, None] = no reauth in days information
        '''
        DAYS_90_SECS  = 7776000    # =90*86,400

        reauth_secs =  self.token_pw_data.get('valid_reauth_secs', None)
        if reauth_secs is None:
            # No reauth time/method field in token_pw. If filtering by days,
            # return so an alert will not be generated. Otherwise we are
            # just getting information
            if in_days_filter is not None:
                return (0, None)
            return (0, 'No Reauth Information')

        reauth_secs += DAYS_90_SECS

        reauth_method =  self.token_pw_data.get('valid_reauth_method', None)
        reauth_method = ''  if reauth_method is None \
                            else f"{AUTH_METHOD_FNAME.get(reauth_method, 'NoInfo')}"

        days_to_reauth =  int((reauth_secs - time_now_secs()) / 86400)
        reauth_date = format_date(reauth_secs)

        # Return the number of days and message
        if in_days_filter is None:
            if days_to_reauth < 0:
                return (abs(days_to_reauth),
                        f"Reauth {reauth_date}, overdue by ±{abs(days_to_reauth)} days")
            return (days_to_reauth, f"Reauth on {reauth_date} ({days_to_reauth} days)")

        # Prepare the filter list and see if the number of days is in the filter list
        if type(in_days_filter) is int: in_days_filter = [in_days_filter]

        # The reauth date has gone by
        if days_to_reauth < 0:
            return (abs(days_to_reauth), f"Reauth overdue by ±{abs(days_to_reauth)} days")

        # A negative item indicates a range of days from that day to 0, add them to the list
        in_days_range = [abs(in_days) for in_days in in_days_filter if in_days < 0]
        if isnot_empty(in_days_range):
            in_days_filter.extend(list(range(in_days_range[0])))
            in_days_filter = [abs(i) for i in in_days_filter]

        if days_to_reauth in in_days_filter:
            return (days_to_reauth, f"Reauth on {reauth_date} ({days_to_reauth} days)")

        return (0, None)

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#            PUSH NOTIFICATION AUTHENTICATION
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def request_auth_code_via_push_notification(self):

        headers = self.get_auth_headers({"Accept": "application/json"})
        url     = f"{self.AUTH_ENDPOINT}/verify/trusteddevice/securitycode"

        icloud_io.put(self, url, headers=headers)

        # Apple answers this endpoint with a 202 (Accepted), not a 200/204
        is_sent = self.response_code in (200, 202, 204)
        self.post_auth_rawdata( f"Auth Code Sent, Push" if is_sent else
                                f"Auth Code Not Sent, Push{self._auth_code_result_code()}")

        return is_sent

#----------------------------------------------------------------------------
    def _auth_code_result_code(self):
        '''
        Return the response code and Apple's serviceError code for the auth code msgs
            ' (423/-22981)'
        '''
        service_error = self._srp_service_error_code(getattr(self.iCloudSession, 'data', {}))
        service_error = f"/{service_error}" if service_error else ''
        return f" ({self.response_code}{service_error})"

#----------------------------------------------------------------------------
    def validate_2fa_push_popup_window_code(self, code):
        '''Verifies a Authentication code received via Apple's 2FA system (HSA2).'''

        headers = self.get_auth_headers()      #{"Accept": "application/json"})
        url     = f"{self.AUTH_ENDPOINT}/verify/trusteddevice/securitycode"
        data    = {"securityCode": {"code": code}}

        try:
            data = icloud_io.post(self, url, data=data, headers=headers,)

        except AppleAcctAPIResponseException as error:
            # Wrong Authentication code
            if error.code == -21669:
                log_error_msg(  f"Apple Acct > {self.account_owner}, "
                                f"Incorrect Authentication Code")
                self.post_auth_rawdata(f"Auth Code Rejected, Push ({error.code})")
                return False

        except Exception as err:
            log_exception(err)
            return False

        # icloud_io.post handles the AppleAcctAPIResponseException, the wrong code
        # (400, serviceError -21669) is only in the response code. Trusting the
        # session and logging in again would fail anyway.
        if self.response_code == 400:
            log_error_msg(  f"Apple Acct > {self.account_owner}, "
                            f"Incorrect Authentication Code")
            self.post_auth_rawdata(f"Auth Code Rejected, Push{self._auth_code_result_code()}")
            return False

        self.trust_session()

        self.is_reauth_needed = False
        self.is_reauth_needed = self._set_is_reauth_needed

        if self.is_reauth_needed:
            valid_msg = 'Rejected'
        else:
            # Code was accepted, Update reauth method and time
            valid_msg = 'Accepted'
            self.update_token_pw_valid_reauth_data()

        log_debug_msg(f"{self.apple_user}, Auth Code {valid_msg}")
        self.post_auth_rawdata(f"Auth Code {valid_msg}, Push")
        post_greenbar_msg('')

        # Return true if 2fa code was successful
        return not self.is_reauth_needed

#----------------------------------------------------------------------------
    def validate_2fa_code(self, auth_code):
        '''
        Validate the auth code entered with the auth method being used (Push or Text).

        Text auth method - The password SRP signin's 2fa challenge (409) also displays the
        Apple device popup window code on the trusted devices before the Text code is sent.
        That code goes to a different endpoint (verify/trusteddevice/securitycode) and is
        always refused by the Text endpoint (verify/phone/securitycode, 400/-21669).
        If the Text code is refused as incorrect and the challenge that sent the popup is
        still live, send the same code once as the device popup window code.

        Every refused code counts with Apple. A mistyped code is 2 wrong attempts here.

        Return: True if the code was accepted
        '''
        if self.is_auth_method_PUSH:
            return self.validate_2fa_push_popup_window_code(auth_code)

        if self.validate_2fa_text_code(auth_code):
            return True

        service_error = self._srp_service_error_code(getattr(self.iCloudSession, 'data', {}))
        if (self.response_code != 400
                or service_error != '-21669'
                or self.is_2fa_challenge_session_live is False):
            return False

        log_info_msg(   f"{self.apple_user}, Text Auth Code refused (400/-21669), "
                        f"Trying it as the Apple device popup window code")

        accepted = self.validate_2fa_push_popup_window_code(auth_code)

        post_event( f"Apple Acct > {self.account_owner}, Text Auth Code refused, "
                    f"Tried as the Apple device popup window code, "
                    f"{'Accepted' if accepted else 'Refused'}")

        return accepted


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#            TEXT MESSAGE AUTHENTICATION
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def get_text_message_phone_numbers(self, auth_data=None):
        '''
        Extract the HSA2 trusted phone numbers from the /appleauth/auth response
        body and update the configuration file Text entries.
            - conf_apple_acct[text_1/text_2/etc] fields.

        auth_data - the /appleauth/auth body already fetched and shared by
            get_trusted_devices. When None (a standalone caller), it is fetched
            here, but only on the SRP 2FA-pending path (TrustToken returns 401).
        '''
        if auth_data is None:
            return

        # Baseline = last-known numbers cached in the token_pw (.tpw) file. A
        # TrustToken session that can not re-read them keeps the found values.
        self.trusted_phone_data = self.token_pw_data.get('trusted_phone_data', [])


        # if auth_data is None and self.login_successful_srp:
        #     try:
        #         auth_data = icloud_io.get(self, self.AUTH_ENDPOINT, headers=self.get_auth_headers())
        #         if self.response_code != 200:
        #             auth_data = None

        #     except Exception:
        #         auth_data = None


        # Apple's HSA2 trusted phone numbers:
        #   [{'id': 1, 'lastTwoDigits': '66', 'numberWithDialCode': ...}, ...]
        # Normalize to the internal {deviceId, phoneNumber} shape used below and
        # persisted to token_pw. Only overwrite the cached list on a real read so
        # an empty/failed fetch does not wipe previously discovered numbers.
        # if auth_data is not None:
        trusted_phone_numbers = (auth_data.get('trustedPhoneNumbers', [])
                                or  (auth_data.get('phoneNumberVerification', {})
                                                .get('trustedPhoneNumbers', [])))

        self.trusted_phone_data = [
                {'deviceId': phone['id'], 'phoneNumber': phone.get('lastTwoDigits', '')}
                for phone in trusted_phone_numbers]
        self._update_token_pw('trusted_phone_data', self.trusted_phone_data)

        # Delete and readd 'text_' items in case anything changed
        conf_auth_methods = self.conf_apple_acct[CONF_AUTH_METHODS]
        # If hwkeys are available, change last_method to 'hwkey'
        if (self.is_auth_method_HWKEY is False and conf_auth_methods[HWKEY] != ''):
            conf_auth_methods[CURRENT] = HWKEY

        # If hwkeys are not available, change last_method to 'push'
        if (self.is_auth_method_HWKEY and conf_auth_methods[HWKEY] == ''):
            conf_auth_methods[CURRENT] = PUSH

        # Clear Text_x phone number
        for auth_method, method_info in conf_auth_methods.items():
            if auth_method.startswith(TEXT):
                conf_auth_methods[auth_method] = ''

        # Reset Text_x phone numbers
        default_text_method = None
        for trusted_phone_item in self.trusted_phone_data:
            auth_method_key = f"text_{trusted_phone_item['deviceId']}"
            conf_auth_methods[auth_method_key] = f"**{trusted_phone_item['phoneNumber']}"
            if default_text_method is None:
                default_text_method = auth_method_key

        # Make sure text_1 is in the conf_auth_methods list
        if TEXT_1 not in self.auth_methods:
            conf_auth_methods[TEXT_1] = ''

        # Make sure last auth is still available if it is text
        last_auth_method = conf_auth_methods[CURRENT]
        if (last_auth_method.startswith(TEXT)
                and conf_auth_methods.get(last_auth_method, '')) == '':
            conf_auth_methods[CURRENT] = default_text_method or PUSH

        return


#----------------------------------------------------------------------------
    def request_auth_code_via_text_msg(self, auth_method):
        '''
        Request Apple send a 6-digit Text Authentication code to a trusted phone number.
        This is the hsa2 path. Use when the trusted device popup does not appear.

        phone_id: The 'id' value from trustedPhoneNumbers (defaults to first available)
        '''
        phone_id = int(auth_method[-1:])

        headers = self.get_auth_headers()
        url     = f"{self.AUTH_ENDPOINT}/verify/phone"
        data    = {"phoneNumber": {"id": phone_id}, "mode": "sms"}

        try:
            icloud_io.put(self, url, data=data, headers=headers)

            if self.response_code in (200, 202, 204):
                log_info_msg(f"{self.apple_user}, Text Authentication Code sent to Phone-{phone_id}")
                self.post_auth_rawdata(f"Auth Code Sent, Text{phone_id}")
                return True

            # Apple accepted the request but refused to send the code. 423 is the
            # rate limiter - too many codes have been requested for this phone
            # number and Apple will not send another one for a while.
            log_error_msg(  f"{self.apple_user}, Apple did not send the Text Authentication "
                            f"Code to Phone-{phone_id}, {self.response_code_desc}")
            self.post_auth_rawdata(f"Auth Code Not Sent, Text{phone_id}{self._auth_code_result_code()}")

            return False

        except Exception as err:
            log_exception(err)

        return False

#----------------------------------------------------------------------------
    def validate_2fa_text_code(self, auth_code):
        '''
        Validate the Text Authentication code entered by the user (hsa2 phone path).
        This is separate from validate_2fa_code() which uses the trusted device path.
        '''
        self.iCloudSession.cookies.list()
        phone_id = int(self.current_auth_method[-1:])

        headers = self.get_auth_headers()
        url     = f"{self.AUTH_ENDPOINT}/verify/phone/securitycode"
        data    = {
            "phoneNumber":  {"id": phone_id},
            "securityCode": {"code": auth_code},
            "mode":         "sms"
        }

        try:
            icloud_io.post(self, url, data=data, headers=headers)

        except AppleAcctAPIResponseException as err:
            if err.code == -21669:
                log_error_msg(f"{self.apple_user}, Incorrect Text Authentication Code")
            self.post_auth_rawdata(f"Auth Code Rejected, Text{phone_id} ({err.code})")
            return False
        except Exception as err:
            log_exception(err)
            return False

        # icloud_io.post handles the AppleAcctAPIResponseException, the wrong code
        # (400, serviceError -21669) is only in the response code. Trusting the
        # session and logging in again would fail anyway.
        if self.response_code == 400:
            log_error_msg(f"{self.apple_user}, Incorrect Text Authentication Code")
            self.post_auth_rawdata(f"Auth Code Rejected, Text{phone_id}{self._auth_code_result_code()}")
            return False

        # Same trust+relogin sequence as validate_2fa_code()
        self.trust_session()

        self.is_reauth_needed = self._set_is_reauth_needed

        if self.is_reauth_needed is False:
            self.update_token_pw_valid_reauth_data()

        self.post_auth_rawdata(f"Auth Code {'Rejected' if self.is_reauth_needed else 'Accepted'}, Text{phone_id}")

        return not self.is_reauth_needed

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#            TRUSE/UNTRUST SESSION
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def trust_session(self):
        '''
        Request session trust to avoid user log in going forward
        '''
        url     = f"{self.AUTH_ENDPOINT}/2sv/trust"
        headers = self.get_auth_headers()

        try:
            icloud_io.get(self, url, headers=headers)

            if self._authenticate_with_token():
                self.is_reauth_needed = self._set_is_reauth_needed
            return True

        except AppleAcctAPIResponseException:
            log_error_msg("Session trust failed")
            self.is_reauth_needed = self._set_is_reauth_needed

        return False

#----------------------------------------------------------------------------
    # The idmsa signin session identifiers. The 'aasp' cookie IS the signin
    # session id (the same value Apple returns in the X-Apple-ID-Session-Id
    # header) and scnt/session_id are its header form.
    SRP_SIGNIN_SESSION_COOKIES = ['aasp']
    SRP_SIGNIN_SESSION_DATA    = ['scnt', 'session_id']

    def clear_srp_signin_session(self):
        '''
        Drop the idmsa signin session identifiers so the next signin/init opens
        a NEW auth session.

        get_auth_headers re-attaches session_id/scnt to every /appleauth/auth
        request. Apple's signin/init only starts a new auth session when the
        request does not already identify one, so if those identifiers still
        point at a session that is sitting at the 2FA step (or one that has
        already been spent), Apple continues THAT session instead of opening a
        fresh one - and then refuses the new M1 proof posted by signin/complete
        with a 401 even though the password is correct.

        delete_cookie_and_session_files() removes the files but not the values
        already read into session_data, so this has to be done separately.
        '''
        try:
            self.scnt       = ''
            self.session_id = ''
            for session_data_item in self.SRP_SIGNIN_SESSION_DATA:
                dict_del(self.session_data, session_data_item)

            if self.iCloudSession is None:
                return

            cookies = self.iCloudSession.cookies
            cleared_cookies = [ cookie_name
                                for cookie_name in self.SRP_SIGNIN_SESSION_COOKIES
                                if cookies.delete(cookie_name)]
            if cleared_cookies:
                cookies.save()

            log_debug_msg(  f"{self.apple_user}, Cleared SRP Signin Session, "
                            f"Cookies-{cleared_cookies}")

        except Exception as err:
            log_exception(err)

#----------------------------------------------------------------------------
    def untrust_session_and_authenticate(self):
        '''
        Initialize the session file and authenticate the apple account access. This
        will force Apple to display a new Authentication code
        '''

        # Keep the working session. If Apple refuses the password sign-in below
        # (502, 503, 500, etc), no auth code was requested and blanking the tokens
        # would leave a logged-in account logged out ('not logged into' on the
        # next Request Auth Code, Login Failed retries).
        saved_session        = {key: self.session_data.get(key)
                                    for key in self.TRUSTED_SESSION_KEYS}
        was_login_successful = self.login_successful

        self.session_data['session_token'] = ''
        self.session_token = ''

        # The trust token is sent in the signin/complete trustTokens. An expired one
        # (reauth needed) gets the 409 2fa challenge the Auth Code is requested against.
        # With trustTokens [] Apple refused the correct password as a bad one (401,
        # serviceError -20101, issue #763). A still valid token gets a 200 (no 2fa
        # challenge), so it is only blanked when the session is still trusted
        # (Refresh Security Key names needs the 409).
        # The blanked token is kept in untrusted_trust_token for the 401 -20101 retry below.
        if self.is_reauth_needed is False:
            if isnot_empty(self.session_data.get('trust_token')):
                self.untrusted_trust_token = self.session_data['trust_token']
            self.session_data['trust_token'] = ''
            self.trust_token = ''

        log_debug_msg(  f"{self.apple_user}, Untrust Session, "
                        f"Reauth Needed-{self.is_reauth_needed}, "
                        f"TrustToken-{'Kept' if self.session_data.get('trust_token') else 'None'}, "
                        f"Saved TrustToken-{'Yes' if self.untrusted_trust_token else 'No'}")

        self.delete_trust_cookie()

        # The password sign-in that follows must open a brand new idmsa signin
        # session - the one identified by the current session_id/scnt/aasp is
        # either spent or stuck at the 2FA step and Apple will refuse it (401)
        self.clear_srp_signin_session()

        self.authenticate()

        # Issue #763 - Apple refused the correct password sent with trustTokens []
        # (401 -20101). Sign in again with the token saved when it was blanked: an
        # expired one gets the 409 2fa challenge, a still valid one a 200 (logged in,
        # no Auth Code). authenticate waits out SRP_SIGNIN_MIN_INTERVAL_SECS first.
        if (self.login_successful_srp is False
                and self.srp_service_error == '-20101'
                and is_empty(self.session_data.get('trust_token'))
                and isnot_empty(self.untrusted_trust_token)):
            log_info_msg(   f"{self.apple_user}, Password Sign-in Refused (401/-20101) with "
                            f"no Trust Token, Retrying with the saved Trust Token")
            post_event( f"Apple Acct > {self.account_owner}, Password Sign-in Refused "
                        f"(401/-20101), Retrying with the saved Trust Token")
            self.session_data['trust_token'] = self.untrusted_trust_token
            self.trust_token = self.untrusted_trust_token

            self.authenticate()

            log_info_msg(   f"{self.apple_user}, Password Sign-in Retry with the saved Trust Token, "
                            f"Successful-{self.login_successful_srp is True} "
                            f"({self.response_code_pw}"
                            f"{'/' + self.srp_service_error if self.srp_service_error else ''})")

        if (self.login_successful_srp is False
                and was_login_successful
                and isnot_empty(saved_session.get('session_token'))):
            self._restore_session_after_failed_signin(saved_session)

#----------------------------------------------------------------------------
    def _restore_session_after_failed_signin(self, saved_session):
        '''
        The password sign-in done to request an auth code failed. Put the session
        values back and log in with them so the account stays logged into.
        login_successful_srp and response_code_pw are left as they are, the reauth
        screen uses them to report why the code was not requested.
        '''
        srp_response_code_pw = self.response_code_pw

        for key, value in saved_session.items():
            if value is not None:
                self.session_data[key] = value

        self.session_token = saved_session.get('session_token', '') or ''
        self.trust_token   = saved_session.get('trust_token', '') or ''

        login_successful = self._authenticate_with_token()
        if login_successful:
            self.login_successful = True
            self.is_reauth_needed = self._set_is_reauth_needed

        self.login_successful_srp = False
        self.response_code_pw     = srp_response_code_pw

        log_info_msg(   f"{self.apple_user}, Password Sign-in Failed, Restored Session > "
                        f"Login-{'OK' if login_successful else 'Failed'} ({self.response_code}), "
                        f"2fa Needed-{self.is_reauth_needed}")

#----------------------------------------------------------------------------
    # The trusted session values (session/trust tokens, session_id, scnt, etc)
    # are persisted in token_pw_data and the [apple_id].tpw file. They can be
    # snapshotted and restored to re-establish a trusted session.
    TRUSTED_SESSION_KEYS = ['session_token', 'trust_token', 'session_id',
                            'scnt', 'account_country', 'dsid']

    def snapshot_trusted_session(self):
        '''
        Return a copy of the persisted trusted-session values from token_pw_data
        so they can be restored later (see restore_trusted_session). Used before
        a forced password sign-in that would otherwise overwrite them.
        '''
        return {key: self.token_pw_data.get(key)
                    for key in self.TRUSTED_SESSION_KEYS}

#----------------------------------------------------------------------------
    def restore_trusted_session(self, saved_session):
        '''
        Re-establish the trusted session from values previously captured by
        snapshot_trusted_session. Authenticates with the saved trust token
        which, if still valid, re-issues the X-APPLE-WEBAUTH-HSA-TRUST cookie
        and avoids forcing the user back into a 2FA prompt.

        Return:
            True  - Trusted session restored
            False - Saved trust token no longer valid (account remains NEEDS-2FA)
        '''
        if is_empty(saved_session.get('trust_token')):
            return False

        for key, value in saved_session.items():
            if value is not None:
                self.session_data[key] = value
                self.token_pw_data[key] = value

        self.session_token = saved_session.get('session_token', '')
        self.trust_token   = saved_session.get('trust_token', '')

        login_successful = self._authenticate_with_token()
        self.is_reauth_needed = self._set_is_reauth_needed

        log_debug_msg(f"{self.apple_user}, Restore Trusted Session > "
                        f"Successful-{login_successful}, 2fa Needed-{self.is_reauth_needed}")

        return login_successful


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#            HARDWARE KEY (FIDO2) AND SOFTWARE KEY AUTHENTICATION
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def get_hwkey_names(self, auth_data=None):
        '''
        Get the registered hardware key names from Apple (AUTH_ENDPOINT GET) from the data received
        from Apple. Then extract them and update the configuration file HwKey entries.
            - conf_apple_acct[CONF_AUTH_METHODS][HWKEY] field.

        auth_data - the /appleauth/auth body already fetched and shared by
            get_trusted_devices. When None (a standalone caller), it is fetched
            here on the SRP 2FA-pending path.
        '''
        self.hwkey_names = self.auth_methods.get(HWKEY, '')

        # /appleauth/auth only returns keyNames when a fresh SRP sign-in has put
        # the idmsa session into the 2FA-pending (409) state. On the TrustToken
        # path it always returns 401, so keep the cached value (auth_method_value)
        # instead of overwriting it with an empty result.
        if auth_data is None and self.login_successful_srp:
            data = icloud_io.get(self, self.AUTH_ENDPOINT,
                                    headers=self.get_auth_headers())
            if self.response_code == 200:
                auth_data = data

        # A 200 response is the authoritative account state. An empty or
        # absent keyNames means the security keys were removed from the Apple
        # Account, so reset hwkey_names to '' rather than keeping the stale
        # cached value. Only the non-200 (401 TrustToken) path keeps the cache.
        if auth_data is not None:
            self.hwkey_names = list_to_str(auth_data.get('keyNames') or [])

        self.token_pw_data[HWKEY] = self.hwkey_names
        self._write_token_pw_file()

        return True

#............................................................................
    def refresh_hwkey_names_preserve_trust(self):
        '''
        Refresh the registered security key (hwkey) names without permanently
        losing the trusted session.

        Reading the key names requires Apple's /appleauth/auth 2FA-challenge
        state, which can only be reached by a password (SRP) sign-in that is not
        backed by a trust token. That sign-in puts the account into a NEEDS-2FA
        state. To avoid forcing the user to re-enter a 2FA code, the trusted
        session values (persisted in token_pw_data/.tpw) are snapshotted before
        the sign-in and restored afterward via a TrustToken authentication.

        Return:
            True - hwkey names refreshed (self.hwkey_names updated)
        '''
        # Snapshot before the forced password sign-in overwrites these values
        saved_session = self.snapshot_trusted_session()
        was_trusted   = isnot_empty(saved_session.get('trust_token'))

        # Force the 2FA-challenge state and read the key names from /appleauth/auth
        # (untrust_session_and_authenticate runs PasswordSRP which sets
        # login_successful_srp, so get_hwkey_names will query the auth endpoint).
        # The blanked tokens are written to the session file by the first request,
        # so the restore must run even if this raises or the session file is left
        # without a trust token and every restart falls back to a password sign-in.
        try:
            self.untrust_session_and_authenticate()
            self.get_hwkey_names()

        finally:
            # Restore the trusted session so the user is not knocked into a 2FA prompt.
            # Must run after get_hwkey_names (re-trusting makes /appleauth/auth 401).
            if was_trusted:
                self.restore_trusted_session(saved_session)

        return True

#--------------------------------------------------------------------
    # def get_webauthn_options(self):

    #     url     = self.AUTH_ENDPOINT
    #     headers = self.get_auth_headers()

    #     data    = icloud_io.get(self, url, headers=headers)

    #     return data

#............................................................................
    def authenticate_with_hwkey(self):
        '''
        Authenticate sign-on using a security key
        '''

        self.hwkey_auth_status = False
        self.hwkey_auth_status = self.HwKey.security_key_assertion_ceremony(self.hwkey_names)

        # Update reauth method and time
        if self.hwkey_auth_status:
            self.update_token_pw_valid_reauth_data()

        return self.hwkey_auth_status


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#            HANDLE APPLE ACCOUNT DATA REQUESTS
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def create_AADevices_object(self, config_flow_login=False):
        '''
        Initializes the Family Sharing object, refresh the iCloud device data for all
        devices and create the AADev object containing the data for all locatible devices.

        config_flow_create indicates another Apple acct is being logged into and a new iCloud object
        should be created instead of using the existing iCloud object created when iC3 started
        '''
        try:
            if self.AADevices:
                return self.AADevices

            self.AADevices = iCloud_AppleAcctDevices(self, self.iCloudSession, self.params)

            log_debug_msg(f"{self.apple_user}, Create iCloud object {self.apple_user}")

            return self.AADevices

        except Exception as err:
            log_exception(err)

            return None

#----------------------------------------------------------------------------
    def refresh_icloud_data(self, locate_all_devices=None,
                                    requested_by_devicename=None,
                                    device_id=None):
        '''
        Refresh the iCloud device data for all devices and update the AADev object
        for all locatible devices that are being tracked by iCloud3.
        '''
        try:
            if self.is_AADevices_setup_complete is False:
                return False

            elif self.apple_id in Gb.AppleAcct_error_by_apple_id:
                return False

            elif self.AADevices:
                locate_all_devices = locate_all_devices      if locate_all_devices is not None \
                                else self.locate_all_devices if self.locate_all_devices is not None \
                                else True

                self.AADevices.refresh_device(  locate_all_devices=locate_all_devices,
                                                requested_by_devicename=requested_by_devicename,
                                                device_id=device_id)
            else:
                # Refresh, then Create all devices
                self.create_AADevices_object()

            return True

        except Exception as err:
            log_exception(err)

        return False

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#            OTHER SUPPORT FUNCTIONS
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
    def play_sound(self, device_id, subject="Find My iPhone Alert"):
        '''
        Send a request to the device to play a sound.
        It's possible to pass a custom message by changing the `subject`.
        '''

        data = self.AADevices.play_sound(device_id, subject)
        return data

#----------------------------------------------------------------------------
    def __repr__(self):
        try:
            return f"⢸{self.apple_id_account_owner}⡇"
        except:
            return "⢸NotSetUp⡇"

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#       EXCEPTION HANDLERS
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
'''Library exceptions.'''


class AppleAcctException(Exception):
    '''Generic iCloud exception.'''
    pass

#----------------------------------------------------------------------------
class AppleAcctAPIResponseException(AppleAcctException):
    '''iCloud response exception.'''
    def __init__(self, reason, code=None, retry=False):

        self.reason = reason
        self.code = code
        message = reason or "Could not connect to iCloud Location Servers"
        if code:
            message += (f" (Error Code {code})")
        if retry:
            message += ". Retrying ..."

        super(AppleAcctAPIResponseException, self).__init__(message)

#----------------------------------------------------------------------------
class AppleAcctManagerNotActivatedException(AppleAcctAPIResponseException):
    '''iCloud service not activated exception.'''
    pass

#----------------------------------------------------------------------------
class AppleAcctFailedLoginException(AppleAcctException):
    '''iCloud failed login exception.'''
    pass

#----------------------------------------------------------------------------
class AppleAcct2FARequiredException(AppleAcctException):
    '''iCloud 2SA required exception.'''
    pass

#----------------------------------------------------------------------------
class AppleAcctNoDevicesException(AppleAcctException):
    '''iCloud no device exception.'''
    pass
