#------------------------------------------------------------------------------
#
#   TOGETHER GROUPS
#
#   Devices that are away from a zone (not_home or in a StatZone) and are
#   together are kept in a group for the whole trip. A 'Together > (...)'
#   msg is posted on all devices EvLogs when someone joins the group and when
#   someone leaves a group that still has more than one member.
#
#   The groups are updated after each device is updated (update_together_groups)
#   and the msgs are posted once at the end of the 5-sec loop (post_together_msgs)
#   since all of an Apple Acct's devices are located by the same refresh. A Left
#   msg waits TOGETHER_LEFT_DELAY_SECS so members arriving at a zone a few secs
#   apart do not post one (the group ends instead, which posts nothing).
#
#   The names are the HA Person the device_tracker is assigned to, or the
#   device's fname when it is not assigned to a Person.
#
#   Join (link two away devices, linked devices are merged into one group,
#   A-B and B-C makes A-B-C):
#       - Both in the same StatZone
#       - Within TOGETHER_DIST_M (+ the distance that can be traveled between
#         the two location times) with locations taken within TOGETHER_LOC_SECS
#       - Left the same zone within TOGETHER_EXIT_SECS of each other, both
#         left it within TOGETHER_EXIT_RECENT_SECS and their distances from Home
#         are within TOGETHER_HOME_DIST_M. Devices traveling together are
#         located 3-15 secs apart (100-400m at highway speeds), the zone exit
#         links them before the distance between locations is useable.
#
#   Leave:
#       - The device enters a real zone (a StatZone is still Away)
#       - The device is more than TOGETHER_APART_M (+ the distance that can be
#         traveled between the two location times) from every other member
#         on TOGETHER_APART_CNT updates in a row (not if they share a StatZone)
#       - The device's location is older than TOGETHER_STALE_SECS (not when it
#         is in a StatZone). Stopped devices are located less often, so it is
#         not compared to the other members' location times.
#
#   12/17 Replaces the Together msg posted for each device in
#   det_interval.post_near_devices_msg
#
#------------------------------------------------------------------------------

from ..global_variables     import GlobalVariables as Gb
from ..const                import (NOT_HOME_ZONES, )
from ..utils.utils          import (list_to_str, )
from ..utils.messaging      import (post_event, log_exception, )
from ..utils.time_util      import (time_now_secs, datetime_local, )


TOGETHER_DIST_M           = 500
TOGETHER_LOC_SECS         = 60
TOGETHER_MAX_SPEED_MPS    = 35      # 125 km/h, distance a device can travel between staggered locations
TOGETHER_EXIT_SECS        = 180
TOGETHER_EXIT_RECENT_SECS = 600
TOGETHER_HOME_DIST_M      = 1000
TOGETHER_APART_M          = 2000
TOGETHER_APART_CNT        = 2
TOGETHER_STALE_SECS       = 1800
TOGETHER_LEFT_DELAY_SECS  = 180


#------------------------------------------------------------------------------
def reset_together_groups():
    '''
    Clear the groups when iCloud3 starts or restarts (the Device objects are rebuilt)
    '''
    Gb.together_groups = []

#------------------------------------------------------------------------------
def update_together_groups(Device):
    '''
    The Device's location was updated. Remove it from its group if it entered a
    zone or moved apart. The msgs are posted at the end of the 5-sec loop.

    Gb.together_groups - list of groups, each group is a dict:
        {'devicenames': [devicenames in the order they joined],
         'posted_names': [names in the last Together msg posted],
         'left_secs': {name: time it was first missing from the group}}
    '''
    try:
        _remove_missing_devices()
        _check_device_left_group(Device)
        _prune_groups()

    except Exception as err:
        log_exception(err)

#------------------------------------------------------------------------------
def post_together_msgs():
    '''
    Run at the end of the 5-sec loop. Drop stale devices, link the away devices
    into groups and post the Together msg for each group that changed.
    '''
    if Gb.is_initial_locate_complete is False:
        return

    try:
        _remove_missing_devices()
        _check_stale_devices()
        _join_away_devices()
        _prune_groups()

        for group in Gb.together_groups:
            _post_together_msg(group)

    except Exception as err:
        log_exception(err)

#------------------------------------------------------------------------------
def _prune_groups():
    Gb.together_groups = [group for group in Gb.together_groups
                                if len(group['devicenames']) > 1]

#------------------------------------------------------------------------------
def _is_away(Device):
    ''' Not in a real zone (not_home or in a StatZone) with a location '''
    return (Device.loc_data_secs > 0
            and (Device.loc_data_zone in NOT_HOME_ZONES
                or Device.StatZone is not None))

def _group_of(Device):
    for group in Gb.together_groups:
        if Device.devicename in group['devicenames']:
            return group
    return None

def _group_Devices(group):
    return [Gb.Devices_by_devicename[devicename]
                    for devicename in group['devicenames']
                    if devicename in Gb.Devices_by_devicename]

def _travel_allowance_m(Device, _Device):
    '''
    Devices are located at different times. The distance they can travel between
    the two location times is added to the distance limits.
    '''
    return TOGETHER_MAX_SPEED_MPS * abs(Device.loc_data_secs - _Device.loc_data_secs)

def _dist_apart_m(Device, _Device):
    return _Device.distance_m(Device.loc_data_latitude, Device.loc_data_longitude)

def _is_same_statzone(Device, _Device):
    return (Device.StatZone is not None
            and Device.StatZone is _Device.StatZone)

#------------------------------------------------------------------------------
def _remove_missing_devices():
    for group in Gb.together_groups:
        group['devicenames'] = [devicename for devicename in group['devicenames']
                                    if devicename in Gb.Devices_by_devicename]

#------------------------------------------------------------------------------
def _check_device_left_group(Device):
    '''
    The Device was just updated. Remove it from its group if it entered a zone
    or has been apart from the other members on the last TOGETHER_APART_CNT updates
    '''
    group = _group_of(Device)
    if group is None:
        Device.together_apart_cnt = 0
        return

    if _is_away(Device) is False:
        _remove_from_group(Device, group)
        return

    other_Devices = [_Device for _Device in _group_Devices(group) if _Device is not Device]
    if other_Devices == []:
        return

    is_apart = all(_dist_apart_m(Device, _Device)
                                > TOGETHER_APART_M + _travel_allowance_m(Device, _Device)
                        and _is_same_statzone(Device, _Device) is False
                    for _Device in other_Devices)

    if is_apart:
        Device.together_apart_cnt += 1
        if Device.together_apart_cnt >= TOGETHER_APART_CNT:
            _remove_from_group(Device, group)
            Device.together_left_apart = True
    else:
        Device.together_apart_cnt = 0

#------------------------------------------------------------------------------
def _check_stale_devices():
    for group in Gb.together_groups:
        Devices = _group_Devices(group)
        if Devices == []:
            continue

        # A device in a StatZone is not moving, its older location is still valid
        now_secs = time_now_secs()
        for _Device in Devices:
            if (_Device.StatZone is None
                    and now_secs - _Device.loc_data_secs > TOGETHER_STALE_SECS):
                _remove_from_group(_Device, group)

#------------------------------------------------------------------------------
def _remove_from_group(Device, group):
    if Device.devicename in group['devicenames']:
        group['devicenames'].remove(Device.devicename)
    Device.together_apart_cnt = 0

#------------------------------------------------------------------------------
def _join_away_devices():
    '''
    Link the away devices and add them to a group. A device that is not away
    can not be linked and its left-apart flag is reset so the next trip starts fresh.
    '''
    away_Devices = []
    for _Device in Gb.Devices_by_devicename.values():
        if _is_away(_Device):
            away_Devices.append(_Device)
        else:
            _Device.together_left_apart = False

    for i, Device_a in enumerate(away_Devices):
        for Device_b in away_Devices[i+1:]:
            group_a = _group_of(Device_a)
            group_b = _group_of(Device_b)
            if group_a is not None and group_a is group_b:
                continue
            if _is_linked(Device_a, Device_b) is False:
                continue

            if group_a is None and group_b is None:
                Gb.together_groups.append({'devicenames': [Device_a.devicename, Device_b.devicename],
                                           'posted_names': [], 'left_secs': {}, 'posted_secs': 0})
            elif group_b is None:
                group_a['devicenames'].append(Device_b.devicename)
            elif group_a is None:
                group_b['devicenames'].append(Device_a.devicename)
            else:
                # Merge the two groups. group_a's posted names are kept so
                # group_b's members are posted as joining
                group_a['devicenames'].extend(
                        [devicename for devicename in group_b['devicenames']
                                    if devicename not in group_a['devicenames']])
                Gb.together_groups.remove(group_b)

#------------------------------------------------------------------------------
def _is_linked(Device_a, Device_b):
    if _is_same_statzone(Device_a, Device_b):
        return True

    # A device that split off is not linked again until it is close to the group
    if (abs(Device_a.loc_data_secs - Device_b.loc_data_secs) <= TOGETHER_LOC_SECS
            and _dist_apart_m(Device_a, Device_b)
                    <= TOGETHER_DIST_M + _travel_allowance_m(Device_a, Device_b)):
        return True

    if Device_a.together_left_apart or Device_b.together_left_apart:
        return False

    return _is_same_zone_exit(Device_a, Device_b)

#------------------------------------------------------------------------------
def _is_same_zone_exit(Device_a, Device_b):
    '''
    Both left the same zone at about the same time and are about the same
    distance from Home. zone_enter_name is the last zone entered (the zone
    that was exited), it is not checked if it is not available.
    '''
    if Device_a.zone_exit_secs == 0 or Device_b.zone_exit_secs == 0:
        return False

    now_secs = time_now_secs()
    if (now_secs - Device_a.zone_exit_secs > TOGETHER_EXIT_RECENT_SECS
            or now_secs - Device_b.zone_exit_secs > TOGETHER_EXIT_RECENT_SECS
            or abs(Device_a.zone_exit_secs - Device_b.zone_exit_secs) > TOGETHER_EXIT_SECS):
        return False

    if (Device_a.zone_enter_name and Device_b.zone_enter_name
            and Device_a.zone_enter_name != Device_b.zone_enter_name):
        return False

    try:
        home_dist_a = Device_a.FromZone_Home.zone_dist_m
        home_dist_b = Device_b.FromZone_Home.zone_dist_m
    except:
        return False

    return abs(home_dist_a - home_dist_b) <= TOGETHER_HOME_DIST_M

#------------------------------------------------------------------------------
def _post_together_msg(group):
    '''
    Post 'Together > (names)' when someone joined. Someone who left is posted as
    'Left-(names)' after TOGETHER_LEFT_DELAY_SECS if the group still has more than
    one member (with a join msg if one is posted sooner). A Person's second device
    joining or leaving does not change the names and is not posted.
    The msg is also posted again on the hour (the first 5-sec loop after hh:00) while
    the group has not changed.
    '''
    names     = _group_names(group)
    left_secs = group['left_secs']
    now_secs  = time_now_secs()

    for name in group['posted_names']:
        if name not in names and name not in left_secs:
            left_secs[name] = now_secs
    for name in list(left_secs):
        if name in names:
            left_secs.pop(name)

    joined_names = [name for name in names if name not in group['posted_names']]
    left_names   = [name for name, secs in left_secs.items()
                            if now_secs - secs >= TOGETHER_LEFT_DELAY_SECS]

    # On the hour - the local date-hour ('2026-12-18 14') changed since the last post
    posted_secs    = group.get('posted_secs', 0)
    is_repost_time = (posted_secs > 0
                        and datetime_local(now_secs)[:13] != datetime_local(posted_secs)[:13])

    if (len(names) < 2
            or (joined_names == [] and left_names == [] and is_repost_time is False)):
        return

    event_msg = f"Together > {list_to_str(names)}"
    if left_names:
        event_msg += f", Left > {list_to_str(left_names)}"
    post_event(event_msg)
    group['posted_secs'] = now_secs

    # Members still waiting for the Left delay stay in the posted names
    for name in left_names:
        left_secs.pop(name)
    group['posted_names'] = names + [name for name in left_secs if name not in names]

#------------------------------------------------------------------------------
def _group_names(group):
    '''
    The Person name for each device in the group, the device fname if it is
    not assigned to a Person. A Person with several devices is listed once.
    '''
    person_by_device_tracker = _person_by_device_tracker()

    names = []
    for _Device in _group_Devices(group):
        name = person_by_device_tracker.get(f"device_tracker.{_Device.devicename}", _Device.fname)
        if name not in names:
            names.append(name)

    return names

#------------------------------------------------------------------------------
def _person_by_device_tracker():
    '''
    {device_tracker entity_id: Person name} from the HA Person entities
    '''
    person_by_device_tracker = {}
    try:
        for State in Gb.hass.states.async_all('person'):
            person_name = State.attributes.get('friendly_name', State.entity_id)
            for device_tracker in State.attributes.get('device_trackers', []):
                person_by_device_tracker[device_tracker] = person_name

    except Exception as err:
        log_exception(err)

    return person_by_device_tracker
