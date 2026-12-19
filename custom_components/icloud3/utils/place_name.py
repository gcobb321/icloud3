#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
#
#   Place name of a location, used to name a Stationary Zone after the place it
#   is set up at ('✣Glanerbrook') instead of 'StatZon1'.
#
#   The name comes from the OpenStreetMap Nominatim reverse geocoding service
#   (© OpenStreetMap contributors, ODbL). It is only used when 'USE OSM LOCATION
#   NAME AS ZONE NAME' is turned on, one request per Stationary Zone that is set
#   up (and one for the Home zone's town), so its usage policy (max 1 request/second,
#   an identifying User-Agent, cache results) is met.
#   https://operations.osmfoundation.org/policies/nominatim/
#
#   Name format:
#       - A named place, less than 20 km from Home: the place name ('Citron Bistro')
#       - A named place, 20 km or more from Home: 'Place, Town' ('Ocean Grill, Melbourne')
#       - No name, in the Home zone's town: the street ('301 Shores Drive')
#       - No name, another town: 'Town, Street' ('Indian River, Shores Drive')
#       - No street: the town
#   A house number estimated by OpenStreetMap (US Census TIGER ranges or an
#   addr:interpolation line, the number may not exist) is shown after the street
#   with a ± ('Shores Drive ±191') and dropped when the street has to be shortened.
#   A real house number is kept in the country's order and never dropped.
#
#   Based on PR #762 (vandalon)
#
#<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>

import time
import requests

from ..global_variables import GlobalVariables as Gb
from ..const            import (VERSION, ADDRESS, PLACE, STREET, CITY, )
from ..const_char       import (PLUS_MINUS, )
from .messaging         import (log_debug_msg, )

NOMINATIM_REVERSE_URL = 'https://nominatim.openstreetmap.org/reverse'
USER_AGENT            = f"iCloud3/{VERSION} (Home Assistant integration; https://github.com/gcobb321/icloud3)"
REQUEST_TIMEOUT_SECS  = 3
MIN_SECS_BETWEEN_REQUESTS = 1.5

MAX_NAME_LENGTH       = 24      # A cut name ends at a word within ±NAME_LENGTH_FLEX of this
NAME_LENGTH_FLEX      = 4       # A name up to MAX_NAME_LENGTH + NAME_LENGTH_FLEX is kept whole
MAX_TOWN_LENGTH       = 12      # The town in 'Town, Street'
MIN_STREET_LENGTH     = 6       # Room always left for the street in 'Town, Street'
PLACE_TOWN_MIN_KM     = 20      # A named place this far from Home or more is 'Place, Town'

# Address fields that name the town, small to big (vandalon: municipality must come
# after city), then fallbacks when none of those exist
TOWN_FIELDS = ['village', 'town', 'city', 'municipality', 'suburb', 'hamlet', 'county']

# Countries that put the house number in front of the street ('123 Main St')
NUMBER_FIRST_COUNTRIES = ['us', 'ca', 'gb', 'ie', 'au', 'nz', 'za', 'fr', 'lu', 'in', 'ph', 'sg', 'my', 'il']

_cache = {}             # (lat, long rounded to ~10m): Nominatim result
_last_request_secs = 0
_home_town = None       # The Home zone's town, None until it is looked up

#--------------------------------------------------------------------
def place_name(latitude, longitude):
    '''
    Look up the place name for a location. The device waits for the answer (or the
    timeout) so the StatZone is set up once with its final name.

    Return: (names, reason, location)
        names    - the name, then other names to try when it is used by another zone
                    (['Indian River, Shores Drive', 'Indian River, Shores ±191']),
                    [] when no name is available
        reason   - why there is no name ('' when there is one)
        location - {ADDRESS: full address, PLACE: place name, STREET: street number, CITY: town}, {} when
                    OpenStreetMap did not answer
    '''
    data, reason = _reverse_lookup(latitude, longitude)
    if data is None:
        return [], reason, {}

    try:
        names = format_place_names(data, _get_home_town(), _home_dist_km(latitude, longitude))
        return names, ('' if names else 'No name at this location'), format_location(data)

    except Exception as err:
        log_debug_msg(f"StatZone Place Name > Not available, {err}")
        return [], f"Not available ({type(err).__name__})", {}

#--------------------------------------------------------------------
def _reverse_lookup(latitude, longitude):
    '''
    Get the Nominatim reverse geocoding result for a location

    Return: (data, reason)
        data   - the result, None when it is not available
        reason - why it is not available
    '''
    global _last_request_secs

    try:
        if latitude in [None, 0] or longitude in [None, 0]:
            return None, 'No location'

        cache_key = (round(float(latitude), 4), round(float(longitude), 4))
        if cache_key in _cache:
            return _cache[cache_key], ''

        if Gb.InternetError.is_active:
            return None, 'Internet Error'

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
            return None, f"OpenStreetMap Error {response.status_code}"

        data = response.json()
        if not isinstance(data, dict):
            data = {}
        _cache[cache_key] = data

        return data, ''

    except requests.exceptions.Timeout:
        return None, f"OpenStreetMap did not answer in {REQUEST_TIMEOUT_SECS} secs"

    except Exception as err:
        log_debug_msg(f"StatZone Place Name > Not available, {err}")
        return None, f"Not available ({type(err).__name__})"

#--------------------------------------------------------------------
def _get_home_town():
    '''
    The Home zone's town, looked up once. '' when it is not available (a StatZone
    is then named 'Town, Street'); looked up again the next time.
    '''
    global _home_town

    if _home_town is not None:
        return _home_town

    HomeZone = Gb.HomeZone
    if HomeZone is None:
        return ''

    data, reason = _reverse_lookup(HomeZone.latitude, HomeZone.longitude)
    if data is None:
        log_debug_msg(f"StatZone Place Name > Home zone town not available, {reason}")
        return ''

    _home_town = _town(data.get('address') or {})
    log_debug_msg(f"StatZone Place Name > Home zone town-{_home_town or 'None'}")
    return _home_town

#--------------------------------------------------------------------
def _home_dist_km(latitude, longitude):
    '''
    The location's distance from the Home zone, 0 when there is no Home zone
    '''
    if Gb.HomeZone is None:
        return 0
    return Gb.HomeZone.distance_km(latitude, longitude)

#--------------------------------------------------------------------
def format_place_names(data, home_town='', home_dist_km=0):
    '''
    Build the name from a Nominatim reverse geocoding result:
        - A named place, less than 20 km from Home (or in the Home zone's town): 'Citron Bistro'
        - A named place, 20 km or more from Home: 'Ocean Grill, Melbourne'
        - No name, in the Home zone's town: the street, '301 Shores Drive', 'Shores Drive ±191'
        - No name, another town: 'Indian River, Shores Drive'
        - No street: the town

    Return: the name and, when an estimated house number was dropped to make it fit,
    the name with the number put back (used when the first name is already used)
    '''
    if not isinstance(data, dict):
        return []

    address = data.get('address') or {}
    town    = _town(address)
    place   = _place(data)
    road    = _road(address)

    if road == '' and place == '':
        return [_fit(town, MAX_NAME_LENGTH)] if town else []

    if town == '' or town == home_town:
        town_prefix = ''
        room = MAX_NAME_LENGTH
    else:
        town_prefix = f"{_fit(town, MAX_TOWN_LENGTH)}, "
        room = max(MAX_NAME_LENGTH - len(town_prefix), MIN_STREET_LENGTH)

    # Named place: 'Place, Town' when 20 km or more from Home, the place is cut instead of the town
    if place:
        if town_prefix == '' or home_dist_km < PLACE_TOWN_MIN_KM:
            return [_fit(place, MAX_NAME_LENGTH)]
        return [f"{_fit(place, room)}, {town_prefix[:-2]}"]

    number = address.get('house_number', '').strip()

    # Real number: always kept, in the country's order, the road is cut instead
    if number and _is_estimated_number(data) is False:
        road_room = max(room - len(number) - 1, MIN_STREET_LENGTH)
        if _is_number_first(address):
            return [f"{town_prefix}{number} {_fit(road, road_room)}"]
        return [f"{town_prefix}{_fit(road, road_room)} {number}"]

    if number == '':
        return [f"{town_prefix}{_fit(road, room)}"]

    # Estimated number: after the street, dropped when the street would have to be cut
    estimated_number = f"{PLUS_MINUS}{number}"
    street = f"{road} {estimated_number}"
    if len(street) <= room + NAME_LENGTH_FLEX:
        return [f"{town_prefix}{street}"]

    road_room = max(room - len(estimated_number) - 1, MIN_STREET_LENGTH)
    return [f"{town_prefix}{_fit(road, room)}",
            f"{town_prefix}{_fit(road, road_room)} {estimated_number}"]

#--------------------------------------------------------------------
def format_location(data):
    '''
    The StatZone's OpenStreetMap location, added to its zone attributes:
        {ADDRESS: 'Glanerbrook, Irenelaan, Geleen, Limburg, Nederland',
         PLACE: 'Glanerbrook' ('' when the location has no name),
         STREET: 'Irenelaan 12', '123 Main Street', 'Shores Drive ±191',
         CITY: 'Geleen'}
    '''
    if not isinstance(data, dict):
        return {}

    address = data.get('address') or {}

    return {ADDRESS: data.get('display_name') or '',
            PLACE:   _place(data),
            STREET:  _street(data),
            CITY:    _town(address)}

#--------------------------------------------------------------------
def _fit(text, max_length):
    '''
    Keep the text whole when it is no more than NAME_LENGTH_FLEX characters over
    max_length. Otherwise cut it at a word near max_length (or at max_length when
    there is no word break), with no '…' at the end. The result is never longer than
    max_length + NAME_LENGTH_FLEX.
    '''
    text = text.strip()
    if len(text) <= max_length + NAME_LENGTH_FLEX:
        return text

    cut_at = text.rfind(' ', max(max_length - NAME_LENGTH_FLEX, 1), max_length + NAME_LENGTH_FLEX)
    if cut_at == -1:
        cut_at = max_length

    return text[:cut_at].rstrip(' ,;:-–')

#--------------------------------------------------------------------
def _is_estimated_number(data):
    '''
    The house number is estimated when Nominatim placed it on a road (osm_type 'way',
    place/house): it was interpolated from US Census TIGER address ranges or an
    OSM addr:interpolation line, and that number may not exist. A real address is
    a 'node' or a building.
    '''
    return (data.get('osm_type') == 'way'
            and data.get('category') == 'place'
            and data.get('type') == 'house')

def _is_number_first(address):
    return address.get('country_code', '') in NUMBER_FIRST_COUNTRIES

def _town(address):
    return next((address[field] for field in TOWN_FIELDS if address.get(field)), '')

def _road(address):
    return address.get('road') or address.get('pedestrian') or address.get('footway') or ''

def _street(data):
    '''
    The street and house number: a real number in the country's order ('Irenelaan 12',
    '123 Main Street'), an estimated number after the street ('Shores Drive ±191')
    '''
    address = data.get('address') or {}
    road    = _road(address)
    number  = address.get('house_number', '').strip()
    if road == '':
        return ''
    if number == '':
        return road
    if _is_estimated_number(data):
        return f"{road} {PLUS_MINUS}{number}"
    if _is_number_first(address):
        return f"{number} {road}"
    return f"{road} {number}"

def _place(data):
    '''
    The location's name. A road, the town or a house number is not a place name.
    '''
    address = data.get('address') or {}
    place   = data.get('name') or ''
    if place in [_road(address), _town(address), address.get('house_number', '')]:
        return ''
    return place
