#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   Place name of a location, used to name a Stationary Zone after the place it
#   is set up at ('Geleen - Glanerbrook') instead of 'StatZon1'.
#
#   The name comes from the OpenStreetMap Nominatim reverse geocoding service.
#   It is only used when 'Name the Stationary Zone after the place' is turned on,
#   one request per Stationary Zone that is set up, so its usage policy
#   (max 1 request/second, an identifying User-Agent, cache results) is met.
#   https://operations.osmfoundation.org/policies/nominatim/
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>

import time
import requests

from ..global_variables import GlobalVariables as Gb
from ..const            import (VERSION, )
from .messaging         import (log_debug_msg, )

NOMINATIM_REVERSE_URL = 'https://nominatim.openstreetmap.org/reverse'
USER_AGENT            = f"iCloud3/{VERSION} (Home Assistant integration; https://github.com/gcobb321/icloud3)"
REQUEST_TIMEOUT_SECS  = 5
MIN_SECS_BETWEEN_REQUESTS = 1.5
MAX_NAME_LENGTH       = 40

# Address fields that name the town, most specific first
TOWN_FIELDS = ['city', 'town', 'village', 'municipality', 'hamlet', 'suburb', 'county']

_cache = {}             # (lat, long rounded to ~10m): place name or ''
_last_request_secs = 0

#--------------------------------------------------------------------
def place_name(latitude, longitude):
    '''
    Return the place name for a location as 'Town - Place' ('Geleen - Glanerbrook').
    When the place has no name, the address line is used ('Irenelaan 12, Geleen').
    Return '' when no name is available or the service can not be reached.
    '''
    global _last_request_secs

    try:
        if latitude in [None, 0] or longitude in [None, 0]:
            return ''

        cache_key = (round(float(latitude), 4), round(float(longitude), 4))
        if cache_key in _cache:
            return _cache[cache_key]

        wait_secs = MIN_SECS_BETWEEN_REQUESTS - (time.monotonic() - _last_request_secs)
        if wait_secs > 0:
            time.sleep(wait_secs)
        _last_request_secs = time.monotonic()

        params = {  'lat': latitude,
                    'lon': longitude,
                    'format': 'jsonv2',
                    'zoom': 18,
                    'addressdetails': 1, }
        language = Gb.hass.config.language if Gb.hass else None
        if language:
            params['accept-language'] = language

        response = requests.get(NOMINATIM_REVERSE_URL,
                                params=params,
                                headers={'User-Agent': USER_AGENT},
                                timeout=REQUEST_TIMEOUT_SECS)

        if response.status_code != 200:
            log_debug_msg(f"StatZone Place Name > Error {response.status_code}, {response.text[:200]}")
            return ''

        name = format_place_name(response.json())
        _cache[cache_key] = name

        return name

    except Exception as err:
        log_debug_msg(f"StatZone Place Name > Not available, {err}")
        return ''

#--------------------------------------------------------------------
def format_place_name(data):
    '''
    Build 'Town - Place' or 'Street Number, Town' from a Nominatim reverse geocoding result
    '''
    if not isinstance(data, dict):
        return ''

    address = data.get('address') or {}
    town    = next((address[field]  for field in TOWN_FIELDS
                                    if address.get(field)), '')
    place   = data.get('name') or ''
    road    = address.get('road') or address.get('pedestrian') or address.get('footway') or ''
    street  = f"{road} {address.get('house_number', '')}".strip()

    # A named place: 'Geleen - Glanerbrook'. A road is not a place name.
    if place and place != road and place != town:
        name = f"{town} - {place}" if town else place

    # No name: the address line, 'Irenelaan 12, Geleen'
    elif street:
        name = f"{street}, {town}" if town else street

    else:
        name = town

    name = name.strip()
    if len(name) > MAX_NAME_LENGTH:
        name = name[:MAX_NAME_LENGTH-1].rstrip() + '…'

    return name
