## 🍎 iCloud3 v3.8.2-b1 (11/29/2026)

### 🎉 New and Improved Items
1. **Event Log > Apple Account Traffic** - All data requests and errors are now posted to the Event Log as a hidden item and only visible when _Action > Show Apple Rawdata Traffic_ is selected. Exporting the Event Log includes these records and can be used to help troubleshoot problems related to Apple accounts without turning on Rawdata logging.
2. **Export Event Log** - Changed the device filter to use the one selected for Log Level=Rawdata. Also added the Apple Rawdata Traffic items to the log.
3. **Stale Location Data** - Changed how a stale location is determined to decrease the sensitivity and increase the time used to determine if the data is stale.

### 🐞 Bug Fixes
1. **MacBooks and iMacs** - Fixed a problem where *MacBook*, *MacBook Pro*, *MacBook Air* and *iMac* devices were assigned an *iPhone* device type. They were set up as *Tracked* instead of *Monitored* devices, which caused extra location requests when the Mac was asleep. Existing configurations are corrected when iCloud3 starts. You may want to change these devices to *Monitored* on the *Update Device* screen.
2. **Disabled MobApp devices** - The Configure Devices List and the Mobile App device selection list now show *Disabled in HA* instead of *Unknown MobApp Entity* for disabled Mobile App devices.
3. **Alert Error** - Fixed a timing problem setting up Apple Accounts where an error was adding a message to the Alerts List before it was completely set up.