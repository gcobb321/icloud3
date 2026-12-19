## 🍎 iCloud3 v3.8.4 (12/19/2026)


### 🎉 New and Improved Items
1. **Stationary Zone names from OpenStreetMap** - A new *Special Zones* option names a Stationary Zone after its location instead of *StatZon1*. The location is looked up on OpenStreetMap when the Stationary Zone is set up, and the place name or street address is used as its name (*✣Shores Drive ±191*). The full address, place, street and city are also added to the zone's attributes. The option is off by default. When it is turned on, the Stationary Zone's location is sent to OpenStreetMap. Thanks to @vandalon for the idea and the original code (PR #762).
2. **Clearer Request Auth Code messages** - When Apple refuses the sign-in that requests a new Auth Code, the reauthentication screen now says *Apple refused the Sign-in, try again later* instead of *Invalid Username or Password*. The password was already accepted when iCloud3 started or when the Apple Account was set up. When a code is requested again less than 30 seconds after the last sign-in, a message now says when to submit it again instead of the screen waiting.
3. **Copy Configuration file on new iCloud3 version** - When a new version is installed, the current configuration file is now copied to an *.archive* directory to reduce clutter in the  main Directory. Only the last 5 files are kept.  Beta copies will be deleted when the next newer version is installed.
4. **Together messages** - Devices that are away from a zone and traveling together are kept in a group for the trip. A *Together > (...)* message is posted on each member's Event Log when someone joins or leaves the group, and again every hour while the group is unchanged. It replaces the *Traveling With* message. The *Near Devices* message is now only written to the log file.
5. **DistTo Devices message** - The distance to the other devices is posted only when it changed.
6. **Stationary Zone next to a zone** - A Stationary Zone set up near another zone is made smaller (25m minimum) so the two do not overlap. A device in its Stationary Zone is only moved into the nearby zone when it is inside that zone, not just within the GPS accuracy of it.
7. **Locked Apple Account messages** - When Apple locks the Apple Account, the messages now point only to https://iforgot.apple.com. Signing into www.icloud.com does not unlock it. The Reauth screen says the account is locked instead of *Invalid Username or Password* or *Other Error*, and only the *Apple Acct is Locked* alert is posted (Issue #766).
8. **Log file kept on an HA restart** - An HA restart no longer erases *icloud3.log*. It is added to *icloud3.log-0.log*, which holds the rest of the day, and a new *icloud3.log* is started. Changing the log level to *Rawdata* does the same. At midnight, *icloud3.log-0.log* and *icloud3.log* become *icloud3.log-1.log*. Thanks to @sgerlach for the suggestion (Issue #766).

### 🐞 Bug Fixes
1. **iCloud3 fails to start on HA 2026.12 ('sentinel' object has no attribute 'value')** - On HA 2026.12, entities and devices that were deleted before HA started saving their *disabled_by* value now have an undefined *disabled_by* value instead. iCloud3 could not handle that value when it checked the deleted entities, and the device_tracker platform failed to load. Deleted devices with that value were also skipped without an error message. Both are handled now. Thanks to @sgerlach for finding the problem and providing the fix (Issue #761).
2. **Request Auth Code fails with 'Invalid username/password (401)'** - On some Apple Accounts, Apple refused the sign-in that requests a new Auth Code (401, -20101) even though the password was correct, so no code could be requested. The sign-in was sent without the Apple Account's trust token. The trust token is now sent when reauthentication is needed, and a refused sign-in is retried once with it. Thanks to @johnbr for finding the problem and providing the fix (Issue #763, PR #764).
3. **Waze History Recalculate blocked Waze** - The recalculation sent about 1,000 Waze requests without stopping when Waze returned *Too Many Requests (429)*, so Waze stopped answering tracking requests too. It now runs in the background, one request every 90 seconds, and only while every tracked device is in a zone. It stops on a 429 and resumes where it left off. The Event Log shows its progress and the time left.


## *If you appreciate my work and find iCloud3 useful, one cup would be nice.*
<a href="https://www.buymeacoffee.com/gcobb321" target="_blank">
<img src="https://gcobb321.github.io/icloud3_docs/images/buymeacoffee-docs-button-icon.png" width="150" height="35"></a>

***Thanks***,
***Gary Cobb, aka geekstergary***
