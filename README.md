# DTECH IOT9031 setup on a Mac

Find and set up a DTECH IOT9031 (RS232/RS485/RS422 to Ethernet) from a Mac. DTECH's own setup tool, NetModuleConfig, only runs on Windows, and the adapter may not answer in a web browser.

> **Status:** Finding the adapter and reading its settings has worked on a real IOT9031 (it reports itself as a CH9121). Saving settings has only been confirmed against a simulated adapter so far. Not affiliated with DTECH or WCH.

## What you need

- A Mac with Python 3 (macOS offers to install it the first time you run `python3`)
- The adapter on its own power supply, plugged into the Mac or the same network

The adapter's address doesn't need to match your Mac's. The Mac's network port does need an address of its own.


If macOS offers to install developer tools, accept and run it again. If it asks about incoming or local network connections, click Allow.

Paste everything it prints here.

## 1. Find it
Download dtech_iot9031.py to your Downloads folder.
Connect the adapter straight to the Mac, with its own power supply plugged in. The Mac's Ethernet port won't power it.
Check that the adapter's power light and Ethernet port lights are on.
Leave the Mac's Ethernet on the manual address you set. Turn off any VPN.
Open Terminal and run:
```
python3 dtech_iot9031.py find
```

This only reads. After a reset, ours was at `192.168.1.200` with its RS232 port **off**.

## 2. Set it up

Pick a free address on your network:

```
python3 dtech_iot9031.py setup --ip 192.168.1.50
```

It shows what will change and waits for you to type `yes`. It then saves the old settings to your home folder, writes the new ones and reads them back.

This turns on the RS232 port as a TCP server on port 8222, at 9600 baud, 8 data bits, no parity, 1 stop bit. Change that with `--port`, `--baud`, `--mask` and `--gateway`.

To put the old settings back:

```
python3 dtech_iot9031.py undo
```

Then plug the adapter into your router or switch, and reserve its address in your router.

## 3. Home Assistant with a Monoprice 6-zone amp

Add the **Monoprice 6-Zone Amplifier** integration with this as the port:

```
socket://192.168.1.50:8222
```

To test the amp from the Mac first (`?11` asks for zone 11's status):

```
(printf '?11\r'; sleep 2) | nc -w 3 192.168.1.50 8222
```

A reply containing `>11` means it works. If it connects but nothing comes back, try a null modem adapter between the adapter and the amp.

## If it isn't found

- Check the power and Ethernet lights.
- Turn off any VPN.
- Allow incoming or local network connections if macOS asks.
- To factory reset, hold the reset button while plugging in the power, and let go after about 5 seconds.

## Security

This setup puts no password on the serial connection. Anyone on your network can use it, so don't open its port to the internet.

## Tests

```
python3 -m unittest discover -s tests
```

## Credits

Message format worked out with help from [CursedHardware/ch912x](https://github.com/CursedHardware/ch912x). For a general CH9121 app with a window, see [CH9121-macOS-GUI](https://github.com/Crazycurly/CH9121-macOS-GUI) (its README is in Chinese; not tested here).

MIT license.
