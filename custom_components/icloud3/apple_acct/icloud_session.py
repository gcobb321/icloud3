'''
Customized version of pyicloud.py to support iCloud3 Custom Component

Platform that supports importing data from the iCloud Location Services
and Find My Friends api routines. Modifications to pyicloud were made
by various people to include:
- Original pyicloud - picklepete & Quantame
- https://github.com/picklepete

- Updated and maintained by - Quantame
- 2fa developed by          - Niccolo Zapponi (nzapponi)
- Find My Friends component - Z Zeleknick

The picklepete version used imports for the services, utilities and exceptions
modules. They are now maintained by Quantame and have been modified by
Niccolo Zapponi Z Zeleznick.
These modules and updates have been incorporated into the pyicloud_ic3.py version
used by iCloud3.
'''

from ..global_variables     import GlobalVariables as Gb
from ..const                import (EVLOG_ALERT, APPLE_SERVER_ENDPOINT, APPLE_SERVER_ENDPOINT_IPv4,
                                    HTTP_RESPONSE_CODES,
                                    SIGNIN_CONN_REFUSED_CODE, SIGNIN_CONN_REFUSED_RESPONSE_SECS, )
from ..const_config         import (CONF_ICLOUD_REQUESTS_USE_IPV4, )
from ..const_char           import (CRLF_DOT, )
from ..utils.utils          import (instr, is_empty, isnot_empty, list_add, list_del, list_to_str,
                                    is_running_in_event_loop, )
from ..utils.file_io        import (save_json_file, )
from ..utils.time_util      import (time_now,  time_now_secs, secs_to_time, format_time_age,
                                    secs_since, )
from ..utils.messaging      import (_log, _evlog, post_event, post_alert, post_error_msg, post_rawdata,
                                    log_info_msg, log_error_msg, log_debug_msg, log_warning_msg,
                                    log_exception, )
from ..utils.rawdata_logging import (log_request_data, )

from .icloud_cookie_jar     import PyiCloudCookieJar
from ..support              import test_controls as TEST

#––––––––––––––––––––––––––––––––––
from typing                 import TYPE_CHECKING, Any, NoReturn, Optional, Union, cast
from requests               import Session, adapters
import requests

# from requests.exceptions    import ConnectionError

from os                     import path
from time                   import monotonic
import inspect
import json

# import datetime as dt

from urllib.parse import urlparse

HEADER_DATA = {
    "X-Apple-ID-Account-Country": "account_country",
    "X-Apple-ID-Session-Id": "session_id",
    "X-Apple-Session-Token": "session_token",
    "X-Apple-TwoSV-Trust-Token": "trust_token",
    "scnt": "scnt",
}

DEVICE_STATUS_ERROR_500 = 500
INVALID_GLOBAL_SESSION_421 = 421
APPLE_ID_AUTH_CODE_INVALID_404 = 404
AUTHENTICATION_NEEDED_421_450_500 = [421, 450, 500]
AUTHENTICATION_NEEDED_450 = 450
FINDME_450_ALERT_CNT = 3        # refreshClient 450s in a row before the 'Requests Refused' alert
CONNECTION_ERROR_503 = 503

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
"appIdKey=ba2ec180e6ca6e6c6a542255453b24d6e6e5b2be0cc48bc1b0d8ad64cfe0228f&appleId=APPLE_ID&password=password2&protocolVersion=A1234&userLocale=en_US&format=plist" –header "application/x-www-form-urlencoded" "https://idmsa.apple.com/IDMSWebAuth/clientDAW.cgi"

–data "appIdKey=ba2ec180e6ca6e6c6a542255453b24d6e6e5b2be0cc48bc1b0d8ad64cfe0228f&appleId=APPLE_ID&password=password2&protocolVersion=A1234&userLocale=en_US&format=plist"
–header "application/x-www-form-urlencoded" "https://idmsa.apple.com/IDMSWebAuth/clientDAW.cgi"
'''

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
# IPv4-ONLY HTTP ADAPTER
#
# Apple authentication endpoints (idmsa.apple.com, appleid.apple.com,
# auth.apple.com) only support IPv4. This adapter is always mounted on those
# hosts. All other Apple urls (setup.icloud.com, pNN-fmipweb.icloud.com) use
# the normal adapter (IPv4/IPv6) unless the 'icloud_requests_use_ipv4'
# parameter is True. Then this adapter is mounted on 'https://' and 'http://'
# and every request sent by the iCloudSession uses IPv4. The Find My host
# (pNN-fmipweb.icloud.com) comes from the accountLogin response and can not
# be listed ahead of time, which is why the generic mount is used.
#
# Only the connections are IPv4. DNS still looks up the IPv6 (AAAA)
# addresses, they are just not used.
#
# The connections are bound to the IPv4 'any' address (0.0.0.0). urllib3
# can not bind an IPv6 socket to it, so it skips the IPv6 addresses right
# away (no connect timeout) and connects to the first IPv4 address. This is
# set on this adapter's own connection pool, nothing global is changed, so
# other HA requests and other threads are not affected.
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
class _IPv4OnlyAdapter(adapters.HTTPAdapter):
    '''
    Send the requests over IPv4 only (see the comment above)
    '''
    IPV4_SOURCE_ADDRESS = ('0.0.0.0', 0)

    def init_poolmanager(self, *args, **kwargs):
        kwargs['source_address'] = self.IPV4_SOURCE_ADDRESS
        super().init_poolmanager(*args, **kwargs)

    def proxy_manager_for(self, proxy, **proxy_kwargs):
        proxy_kwargs['source_address'] = self.IPV4_SOURCE_ADDRESS
        return super().proxy_manager_for(proxy, **proxy_kwargs)


#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
# PYICLOUD SESSION
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
# Short response code descriptions for the EvLog RawData Traffic msg, kept short so
# the msg fits on one line. HTTP_RESPONSE_CODES is used for codes not listed.
#   RAWDATA_ENDPOINT_CODES - Depends on the endpoint, Key = (endpoint, code)
#       signin/complete 409 - Password accepted, the 2FA challenge was started
#       securitycode 400    - Wrong Auth Code (-21669)
#       2sv/trust 204       - Session trusted after the Auth Code was accepted
RAWDATA_ENDPOINT_CODES = {
        ('complete', 409):     'Need Code',
        ('securitycode', 204): 'Accepted',
        ('securitycode', 400): 'Bad Code',
        ('trust', 204):        'Trusted',
}
RAWDATA_CODES = {
        200: 'OK',
        202: 'Accepted',
        204: 'OK',
        400: 'Rejected',
        401: 'Bad Password',
        403: 'Denied',
        409: 'Need Code',
        421: 'Reauth',
        423: 'Throttled',
        450: 'Reauth',
        500: 'Server Error',
        503: 'Refused',
}

class iCloudSession(Session):
    '''iCloud session.'''


    def __init__(self, AppleAcct, validate_aa_upw=False):
        self.setup_time = time_now()
        self.AppleAcct  = AppleAcct
        self.Session    = requests.Session()

        self.validate_aa_upw = validate_aa_upw
        if validate_aa_upw is False:
            self.apple_id = AppleAcct.apple_id
            Gb.iCloudSession_by_apple_id[self.apple_id] = self
        else:
            self.apple_id = 'validate_upw'

        self.response      = None # response object  after each requests call
        self.verify        = True
        self.response_code = 0
        self.response_ok   = True
        self.data          = {}

        # An HTTP response was received from Apple (any status code). Used to tell an Apple
        # server refusing the connection from an Internet Connection Error
        self.last_response_secs = 0
        self.response_cnt       = 0

        super().__init__()

        self.headers.update({"Origin":self.AppleAcct.HOME_ENDPOINT,
                            "Referer":self.AppleAcct.HOME_ENDPOINT,})

        # Log the address each request connected to (see _log_connection_address)
        self.hooks['response'].append(self._log_connection_address)

        self.is_all_requests_ipv4 = None
        self.mount_adapters()

#----------------------------------------------------------------------------
    def mount_adapters(self):
        '''
        Mount the http adapters. This is done when the session is created and when
        iCloud3 is restarted (apple_acct_support), which reuses the AppleAcct and this
        session, so a change to the 'icloud_requests_use_ipv4' parameter in Configure
        is used without an HA restart. Nothing is done if the parameter did not change.

        The adapter that is replaced is not closed. A request may still be using it
        (another thread). Its pooled connections are closed when it is freed.
        '''
        is_all_requests_ipv4 = Gb.conf_tracking.get(CONF_ICLOUD_REQUESTS_USE_IPV4, False)
        if is_all_requests_ipv4 == self.is_all_requests_ipv4:
            return

        # Increase the number of connections to prevent timeouts authenticting the
        # Apple Account. Use the IPv4-only adapter for all requests if requested in
        # the configuration parameters. See _IPv4OnlyAdapter.
        if is_all_requests_ipv4:
            adapter = _IPv4OnlyAdapter(pool_connections=20, pool_maxsize=20)
        else:
            adapter = adapters.HTTPAdapter(pool_connections=20, pool_maxsize=20)
        self.mount("https://", adapter)
        self.mount("http://",  adapter)

        # Apple authentication servers do not support IPv6. requests matches mounts by
        # longest prefix first, so these host mounts take priority over the generic
        # https:// mount above for the auth requests only. They are always IPv4, they
        # are only mounted when the session is created.
        if self.is_all_requests_ipv4 is None:
            _ipv4_adapter = _IPv4OnlyAdapter(pool_connections=20, pool_maxsize=20)
            self.mount("https://idmsa.apple.com",   _ipv4_adapter)
            self.mount("https://appleid.apple.com", _ipv4_adapter)
            self.mount("https://auth.apple.com",    _ipv4_adapter)
        else:
            log_info_msg(f"Apple Acct > {self.AppleAcct.apple_user}, "
                        f"Apple Requests Use IPv4 changed to {is_all_requests_ipv4}, "
                        f"Adapter-{type(adapter).__name__}")

        self.is_all_requests_ipv4 = is_all_requests_ipv4

#----------------------------------------------------------------------------
    def _log_connection_address(self, response, *args, **kwargs):
        '''
        Log the IP address (IPv4 or IPv6) the request connected to, to see if the
        'icloud_requests_use_ipv4' parameter is used. It is logged for every request
        while iCloud3 is starting or restarting, and after that (refreshClient, etc.)
        only when the log level is rawdata.

        This is a requests 'response' hook. It runs before the response body is read
        so the connection is still attached to the response.
        '''
        if (Gb.is_icloud3_startup_inprocess is False
                and Gb.is_log_level_rawdata is False):
            return response

        try:
            raw  = response.raw
            conn = getattr(raw, 'connection', None) or getattr(raw, '_connection', None)
            sock = getattr(conn, 'sock', None)
            if sock is None:
                return response

            ip_addr = sock.getpeername()[0]
            host    = urlparse(response.url).hostname

            ip_type = ('IPv4' if ':' not in ip_addr or ip_addr.startswith('::ffff:')
                        else 'IPv6')
            adapter = type(self.get_adapter(response.url)).__name__
            log_info_msg(f"Apple Acct > {self.AppleAcct.apple_user}, Connection Address > "
                        f"{host}, {ip_addr} ({ip_type}), Adapter-{adapter}, "
                        f"UseIPv4Parm-{Gb.conf_tracking.get(CONF_ICLOUD_REQUESTS_USE_IPV4, False)}")

        except Exception as err:
            log_exception(err)

        return response

    # def request(self, method, url, **kwargs):  # pylint: disable=arguments-differ
    def request(self, method, url,
                params=None,
                data=None,
                headers=None,
                cookies=None,
                files=None,
                auth=None,
                timeout=None,
                allow_redirects=True,
                proxies=None,
                hooks=None,
                stream=None,
                verify=None,
                cert=None,
                json=None,
                retried=None,
                retry_cnt=None):

        return self._request(
                method,
                url,
                params=params,
                data=data,
                headers=headers,
                cookies=cookies,
                files=files,
                auth=auth,
                timeout=timeout,
                allow_redirects=allow_redirects,
                proxies=proxies,
                hooks=hooks,
                stream=stream,
                verify=verify,
                cert=cert,
                json=json,
                retried=retried,
                retry_cnt=retry_cnt)

    def _request(self, method, url, **kwargs, ):

        # Prevent SyncWorker threads from blocking indefinitely on hung remote
        # endpoints (notably the connectivity check in internet_error.py). Without
        # a socket-level timeout, requests.get / requests.post can wait forever
        # inside ssl.do_handshake() / sock.recv(), saturating HA's thread pool and
        # leading to the symptoms reported in issue #552.
        try:
            kwargs.setdefault("timeout", 30)

        except Exception as err:
            log_exception(err)


        # callee.function and callee.lineno provice calling function and the line number
        callee = inspect.stack()[2]
        module = inspect.getmodule(callee[0])

        if 'retry_cnt' in kwargs:
            if kwargs['retry_cnt'] is None: kwargs['retry_cnt'] = 0
            pass
        elif Gb.internet_error:
            return {}

        # If data is a str, unconvert it from json format, it will be reconverted  to json later
        if 'data' in kwargs and type(kwargs['data']) is str:
            kwargs['data'] = json.loads(kwargs['data'])
        retry_cnt = kwargs.get('retry_cnt', 0)

        if kwargs.get("timeout") is None:
            kwargs["timeout"] = 30

        log_request_data('Request', method, url, kwargs, self.AppleAcct)


        # Log Response data to  the icloud3.log file
        # is_log_level_rawdata = (url.endswith('refreshClient') is False)
        # if Gb.is_log_level_rawdata or is_log_level_rawdata or Gb.is_icloud3_initial_startup:
        #     _hdr = (f"{self.AppleAcct.apple_user}, {method}, Request-"
        #             f"{url.split('/')[-1]}")
        #     _data = {'url': url[8:], 'retry': kwargs.get("retry_cnt", 0)}
        #     _data.update(kwargs)
        #     log_data(_hdr, _data, is_log_level_rawdata=is_log_level_rawdata)

        kwargs.pop("retried", False)
        kwargs.pop("retry_cnt", 0)

        if 'data' in kwargs and type(kwargs['data']) is dict:
            kwargs['data'] = json.dumps(kwargs['data'])

        self.response = None


        #++++++++++++++++ REQUEST ICLOUD DATA ++++++++++++++++
        try:
            if (TEST.INTERNET_ERROR
                    and Gb.InternetError.status_check_cnt < TEST.INTERNET_ERROR_COUNTER):
                post_alert(f"Internet Connection Error > Test Started, Error Generated")
                raise requests.exceptions.ConnectionError

            # A new SRP signin is starting. Clear the locked status from an earlier signin
            # so it is set from this signin's response, not from before it was unlocked
            if url.endswith('signin/init'):
                self.AppleAcct.account_locked = False

            # TEST CODE - Simulate Apple's locked Apple Acct response (ACCT_LOCKED_USERNAME)
            if self._is_test_acct_locked(url):
                response = self._test_acct_locked_response(url)
            else:
                request_start_secs = monotonic()
                response = Session.request(self, method, url, **kwargs)
                self.last_response_secs = time_now_secs()
                self.response_cnt      += 1
                self._track_request_time_and_450(url, response, monotonic() - request_start_secs)

            try:
                self.data = data = response.json()
                self.response = response

                if response.ok is False:
                    self._check_service_error_account_locked(data)

            except Exception as err:
                self.data = data = {}

        #++++++++++++++++ REQUEST ICLOUD DATA +++++++++++++++

        except (requests.exceptions.SSLError) as err:
            Gb.InternetError.AppleAcct_error_msg  = err
            Gb.InternetError.AppleAcct_error_code = self.response_code

            self.response_code = 403.9
            self.response_ok   = False
            self._post_apple_rawdata(url, code_desc='SSL Error')

            post_error_msg( f"iCloud3 Error > An SSL error occurred connecting to Apple Servers, "
                            f"You may not be authorized access > "
                            f"iCloudServerSuffix-`{Gb.icloud_server_suffix}`, "
                            f"Error-{err}")

            return {}

        except (requests.exceptions.ChunkedEncodingError,
                requests.exceptions.ConnectionError,
                requests.exceptions.ConnectTimeout,
                requests.exceptions.HTTPError,
                requests.exceptions.InvalidURL,
                requests.exceptions.InvalidHeader,
                requests.exceptions.InvalidProxyURL,
                requests.exceptions.ProxyError,
                requests.exceptions.ReadTimeout,
                requests.exceptions.RetryError,
                # requests.exceptions.SSLError,
                requests.exceptions.StreamConsumedError,
                requests.exceptions.Timeout,
                requests.exceptions.TooManyRedirects,
                requests.exceptions.UnrewindableBodyError,
                requests.exceptions.URLRequired,
                OSError,
                ) as err:

            # The Apple signin server dropped the connection but another Apple server just
            # answered. The login failed, the Internet is up (12/11 17:53, signin/init
            # ConnectionError while accountLogin got a 421 the same second)
            if self._is_signin_connection_refused(url):
                self.response_code = SIGNIN_CONN_REFUSED_CODE
                self.response_ok   = False
                self._post_apple_rawdata(url, f" ({type(err).__name__})", code_desc='Refused')
                log_info_msg(   f"{self.apple_user}, Apple signin server refused the connection, "
                                f"Last Apple response-{secs_since(self.last_response_secs)} secs ago, "
                                f"Not an Internet Connection Error ({type(err).__name__})")
                return {}

            self.response_code = 104.9
            self.response_ok   = False
            self._post_apple_rawdata(url, f" ({type(err).__name__})", code_desc='No Connection')

            # Err may be a long message with url parameters and python object info. If so, remove it
            err_msg = str(err)
            url_parm = err_msg.find('?')    # Beginning of URL parameters
            obj_end  = err_msg.find('>:')   # End of 'object at 0x...>:
            if url_parm > 0:
                err_msg = f"{err_msg[0:url_parm]},{err_msg[obj_end+2:]}" if obj_end > 0 else err_msg[0:url_parm]

            Gb.internet_error = True
            Gb.InternetError.internet_error_msg  = err
            Gb.InternetError.internet_error_code = self.response_code

            return {}

        except Exception as err:
            log_exception(err)
            self._raise_error(-3, f"Error setting up iCloud Server Connection ({err})")
            return {}

        content_type   = response.headers.get("Content-Type", "").split(";")[0]
        json_mimetypes = ["application/json", "text/json"]

        self.response_code = response.status_code
        self.response_ok   = response.ok


        log_request_data('Response', method, url, kwargs, self.AppleAcct, response)
        # _log(f"{self.data=}")

        # A 400 is used by Apple for several errors (signin/init -900007, wrong auth code
        # -21669). Show Apple's serviceError code so the cause is in the log line.
        # A 409 on signin/complete is the 2FA challenge, show the authType (hsa2)
        service_error = ''
        if response.ok is False:
            try:
                # Apple uses 'serviceErrors' or 'service_errors' (verify/trusteddevice/securitycode)
                service_errors = data.get('serviceErrors') or data.get('service_errors')
                service_error = f" ({service_errors[0]['code']})"
            except Exception:
                try:
                    if self.response_code == 409 and data.get('authType'):
                        service_error = f" ({data['authType']})"
                except Exception:
                    pass
        self._post_apple_rawdata(url, service_error)

        # Validating the apple_id/password, code=409 is valid, code=401 is invalid
        if (url.startswith(APPLE_SERVER_ENDPOINT['auth_url'])
                and response.status_code in [401, 409]):
            return response.status_code

        for header_key, session_arg in HEADER_DATA.items():
            response_header_value = response.headers.get(header_key)
            if response_header_value:
                self.AppleAcct.session_data.update({session_arg: response_header_value})

        # cookie variable reference - self.ookies._cookies['.apple.com']['/']['acn01'].expires
        if self.AppleAcct.validate_aa_upw is False:
            try:
                cast(PyiCloudCookieJar, self.cookies).save()
                log_debug_msg(f"Saved cookies data to file {self.AppleAcct.cookies_filename_short}")

            except (OSError, ValueError) as err:
                log_warning_msg(f"Failed to saved cookies data to file {self.AppleAcct.cookies_filename_short}, "
                                f"Error-{err}")

            save_json_file(self.AppleAcct.session_filename, self.AppleAcct.session_data)

        if data and "webservices" in data:
            try:
                self.AppleAcct.findme_url_root = data["webservices"]['findme']["url"]
                self.AppleAcct._update_token_pw('findme_url', self.AppleAcct.findme_url_root)
            except:
                pass

        try:

            if (response.ok is False
                    and (content_type not in json_mimetypes
                        or response.status_code in AUTHENTICATION_NEEDED_421_450_500)):

                # Handle re-authentication for Find My iPhone
                if (response.status_code in AUTHENTICATION_NEEDED_421_450_500
                        and ((self.AppleAcct.findme_url_root is None and retry_cnt == 1)
                            or (self.AppleAcct.findme_url_root
                                and url.startswith(self.AppleAcct.findme_url_root)))):

                    log_debug_msg(  f"{self.AppleAcct.apple_user}, "
                                    f"Authenticating Apple Account ({response.status_code})")

                    kwargs["retried"] = True
                    retry_cnt += 1
                    kwargs['retry_cnt'] = retry_cnt

                    try:
                        # If 421/450/503, retry sign in request
                        # srp_wait=False - Do not hold up the tracking loop waiting
                        # to send another Password SRP signin, skip it instead
                        # A Configure login replaced this AppleAcct, the restart on exit uses
                        # the new one. Signing in with this one would overwrite its session.
                        if self.AppleAcct.is_replaced:
                            log_debug_msg(f"{self.apple_user}, AppleAcct was replaced, "
                                            f"Authentication not done (RetryCnt-{retry_cnt})")
                            retry_cnt = 3

                        elif retry_cnt <= 2:
                            self.AppleAcct.authenticate(refresh_session=True, srp_wait=False)

                            # The token was refused and the Password SRP signin failed. Do not
                            # send the request again. That runs another full signin a second
                            # later and Apple answers it with a 503 (gee**2**ry@ 11/13 21:04).
                            # The signin is retried later by the next refresh.
                            if self.AppleAcct.login_successful is False:
                                log_debug_msg(f"{self.apple_user}, Authentication Failed, "
                                                f"Request not retried (RetryCnt-{retry_cnt})")
                                retry_cnt = 3

                    except AppleAcctAPIResponseException:
                        log_debug_msg(f"{self.apple_user}, Authentication Failed")
                        return self.request(method, url, **kwargs)

                    if (retry_cnt <= 2
                            and response.status_code in AUTHENTICATION_NEEDED_421_450_500):
                                                        # CONNECTION_ERROR_503]):
                        log_debug_msg(f"{self.apple_user}, "
                                            f"AUTHENTICTION NEEDED, Code-{response.status_code}, "
                                            f"RetryCnt-{retry_cnt}")


                        return self.request(method, url, **kwargs)

                    error_code, error_reason = self._resolve_error_code_reason(data)

                    self._raise_error(response.status_code, error_reason)

        except Exception as err:
            log_exception(err)

        if content_type not in json_mimetypes:
            return data

        error_code, error_reason = self._resolve_error_code_reason(data)

        if error_reason:
            self._raise_error(error_code, error_reason)

        return data

    #--------------------------------------------------------------------
    def _is_signin_connection_refused(self, url):
        '''
        A connection error on an Apple signin server (idmsa) request is Apple refusing the
        signin when another Apple server answered within SIGNIN_CONN_REFUSED_RESPONSE_SECS
        (the token accountLogin is sent just before the Password signin). Treating it as an
        Internet Connection Error paused and resumed all tracking on every refresh and
        stopped the login retry (12/11).

        Return:
            True  - Apple refused the signin connection, the Internet is up
            False - Not a signin request, or no recent Apple response (Internet error)
        '''
        if TEST.INTERNET_ERROR:
            return False

        signin_urls = (APPLE_SERVER_ENDPOINT['auth'], *APPLE_SERVER_ENDPOINT_IPv4.values())

        return (url.startswith(signin_urls)
                and self.last_response_secs > 0
                and secs_since(self.last_response_secs) <= SIGNIN_CONN_REFUSED_RESPONSE_SECS)

    #--------------------------------------------------------------------
    def _track_request_time_and_450(self, url, response, request_secs):
        '''
        Save how long the accountLogin took and count the Find My (refreshClient)
        450 responses in a row. A normal reauth is 450 -> accountLogin -> 200. Several
        450s in a row after successful logins is a network problem (gkelly 12/03,
        Starlink, logins took 1-2 mins). The AppleAcct posts an alert explaining it.
        '''
        try:
            AppleAcct = self.AppleAcct
            if url.endswith('/accountLogin'):
                AppleAcct.login_request_secs = round(request_secs)

            if (AppleAcct.findme_url_root is None
                    or url.startswith(AppleAcct.findme_url_root) is False):
                return

            # Only count a 450 after a successful login. When the reauth failed, the
            # 450 is the login failure, not refused location requests (gee**2**ry@ 12/11)
            if response.status_code == 450:
                if AppleAcct.login_successful is False:
                    return
                AppleAcct.findme_450_cnt += 1
                if AppleAcct.findme_450_cnt == FINDME_450_ALERT_CNT:
                    AppleAcct.post_location_refused_alert()

            elif response.ok:
                if AppleAcct.location_refused_alert_posted:
                    AppleAcct.post_location_refused_alert(cleared=True)
                AppleAcct.findme_450_cnt = 0

        except Exception as err:
            log_exception(err)

    #--------------------------------------------------------------------
    def _post_apple_rawdata(self, url, service_error='', code_desc=None):
        '''
        Post the Apple request msg in the EvLog RawData Traffic

            •• Apple. > gco**1**21@, RefreshClient, Code-450, Reauth
            •• Apple. > gco**1**21@, Phone, Code-423 (-22981), Locked

        service_error - Apple's serviceError code, the 409 authType or the request
            exception name, ' (-21669)'
        code_desc - Used for the iCloud3 request error codes (104.9, 403.9) that are not
            in HTTP_RESPONSE_CODES
        '''
        try:
            endpoint = url.split('/')[-1].split('?')[0]
            if code_desc is None:
                code_desc = (RAWDATA_ENDPOINT_CODES.get((endpoint.lower(), self.response_code))
                            or RAWDATA_CODES.get(self.response_code)
                            or HTTP_RESPONSE_CODES.get(self.response_code, 'Unknown'))
            post_rawdata(self.AppleAcct.apple_id,
                        f"Apple. > {self.AppleAcct.apple_user}, "
                        f"{endpoint[:1].upper()}{endpoint[1:]}, "
                        f"Code-{self.response_code}{service_error}, "
                        f"{code_desc}")
        except Exception as err:
            log_exception(err)

    #--------------------------------------------------------------------
    def _is_test_acct_locked(self, url):
        '''
        TEST CODE - TEST.ACCT_LOCKED_USERNAME is this Apple Acct and this is the Password
        SRP signin/complete request. It is done once.
        '''
        if (TEST.ACCT_LOCKED_USERNAME is None
                or url.endswith('signin/complete') is False
                or TEST.ACCT_LOCKED_USERNAME not in (self.AppleAcct.apple_id,
                                                    self.AppleAcct.apple_user)):
            return False

        TEST.ACCT_LOCKED_USERNAME = None
        post_event( f"{EVLOG_ALERT}TEST > Apple Acct > {self.AppleAcct.apple_user}, "
                    f"Apple Acct Locked (403, -20209) is simulated")
        return True

    @staticmethod
    def _test_acct_locked_response(url):
        '''
        TEST CODE - Apple's signin/complete response for a locked Apple Acct
        '''
        response = requests.models.Response()
        response.status_code = 403
        response.reason      = 'Forbidden'
        response.url         = url
        response.encoding    = 'utf-8'
        response.headers['Content-Type'] = 'application/json;charset=UTF-8'
        response._content    = json.dumps({'serviceErrors': [{
                'code': '-20209',
                'message': ('This Apple Account has been locked for security reasons. '
                            'Visit iForgot to reset your account (https://iforgot.apple.com).'),
                'suppressDismissal': False}]}).encode('utf-8')

        return response

    #--------------------------------------------------------------------
    def _check_service_error_account_locked(self, data):
        '''
        Apple returns the same 403 for an unknown Apple Acct and a locked one. A locked
        one has a serviceError (signin/complete, code -20209):
            'This Apple Account has been locked for security reasons. Visit iForgot
            to reset your account (https://iforgot.apple.com).'
        Set AppleAcct.account_locked so the locked message is displayed. It is reset
        when the next SRP signin/init is sent and from the dsInfo 'locked' item on the
        next successful login.
        '''
        try:
            if isinstance(data, dict) is False:
                return

            # Apple uses 'serviceErrors' or 'service_errors' (verify/trusteddevice/securitycode)
            for service_error in (data.get('serviceErrors') or data.get('service_errors') or []):
                if (str(service_error.get('code')) == '-20209'
                        or 'locked' in str(service_error.get('message', '')).lower()):
                    self.AppleAcct.account_locked = True
                    return

        except Exception as err:
            log_exception(err)

    #--------------------------------------------------------------------
    @staticmethod
    def _resolve_error_code_reason(data):
        '''
        Determine if there is an error message in the data returned.

        Return:
            error code - Error Code
            error reason - Text reason for the error
        '''

        code = reason = None
        if isinstance(data, dict):
            reason = data.get("error")
            reason = reason or data.get("errorMessage")
            reason = reason or data.get("reason")
            reason = reason or data.get("errorReason")

            code = data.get("errorCode")
            code = code or data.get("serverErrorCode")

            if (reason in [1, '1', '2fa Already Processed']
                    or code == 1):
                return None, None

        return code, reason

    #--------------------------------------------------------------------
    @staticmethod
    def _raise_error(code, reason):

        api_error = None
        if code is None and reason is None:
            return

        if reason in ("ZONE_NOT_FOUND", "AUTHENTICATION_FAILED"):
            reason = ("Please log into https://icloud.com/ to manually "
                    "finish setting up your iCloud service")
            api_error = AppleAcctManagerNotActivatedException(reason, code)

        elif code in AUTHENTICATION_NEEDED_421_450_500: #[204, 421, 450, 500]:
            # log_info_msg(f"Apple Account Authentication Code may be needed ({code})")
            return

        elif reason ==  'Missing X-APPLE-WEBAUTH-TOKEN cookie':
            log_info_msg(f"Apple Account Authentication Code may be needed, No WebAuth Token")
            return

        # 2fa needed that has already been requested and processed
        elif reason == '2fa Already Processed':
            return

        elif code == 403:
            reason = f"Apple Authentication Code not requested ({code})"
            return

        elif code == 400:
            reason = f"Apple Authentication Code Invalid ({code})"

        elif code == 404:
            reason = f"iCloud Web Page not Found ({code})"

        elif code == 503:
            reason = f"{HTTP_RESPONSE_CODES[503]}"
            log_info_msg(reason)
            return

        elif reason == "ACCESS_DENIED":
            reason = (reason + ". Please wait a few minutes then try again."
                                "The remote servers might be trying to throttle requests.")

        if api_error is None:
            api_error = AppleAcctAPIResponseException(reason, code)
        elif api_error == 'Invalid Session Token':
            log_debug_msg(api_error)
        else:
            log_error_msg(f"iCloud3 Error > Apple Acct Session Error-{api_error}")

        return
        raise api_error

    @property
    def apple_user(self):
        return self.AppleAcct.apple_user

    #--------------------------------------------------------------------
    @staticmethod
    def _shrink(value):
        return  f"{value[:6]}………{value[-6:]}"

#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   Exceptions (exceptions.py)
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>

class AppleAcctException(Exception):
    '''Generic iCloud exception.'''
    pass

#––––––––––––––––––––––––––––––––––––––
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

#––––––––––––––––––––––––––––––––––––––
class AppleAcctManagerNotActivatedException(AppleAcctAPIResponseException):
    '''iCloud service not activated exception.'''
    pass

#––––––––––––––––––––––––––––––––––––––
class AppleAcctFailedLoginException(AppleAcctException):
    '''iCloud failed login exception.'''
    pass

#––––––––––––––––––––––––––––––––––––––
class AppleAcct2FARequiredException(AppleAcctException):
    '''iCloud 2SA required exception.'''
    pass

#––––––––––––––––––––––––––––––––––––––
class AppleAcctNoDevicesException(AppleAcctException):
    '''iCloud no device exception.'''
    pass