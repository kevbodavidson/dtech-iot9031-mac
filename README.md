# DTECH IOT9031 setup on a Mac

Find and set up a DTECH IOT9031 (RS232/RS485/RS422 to Ethernet) from a Mac. DTECH's own setup tool, NetModuleConfig, only runs on Windows, and the adapter may not answer in a web browser.

> **Status:** Finding the adapter and reading its settings has worked on a real IOT9031 (it reports itself as a CH9121). Saving settings has only been confirmed against a simulated adapter so far. Not affiliated with DTECH or WCH.

## What you need

- A Mac with Python 3 (macOS offers to install it the first time you run `python3`)
- The adapter on its own power supply, plugged into the Mac or the same network

The adapter's address doesn't need to match your Mac's. The Mac's network port does need an address of its own.

## 1. Reset the adapter

1. Unplug its power.
2. Keep the reset button pressed as you plug the power back in, and let go after about 5 seconds. ([DTECH product page](https://www.dtechdmi.com/rs485-rs422-rs232-serial-ethernet-converter-product/))

## 2. Put your Mac on its network

Do this if the adapter is plugged straight into the Mac.

1. Go to **System Settings → Network → your Ethernet adapter → Details → TCP/IP**.
2. Set **Configure IPv4** to **Manually**, IP `192.168.168.10`, mask `255.255.255.0`, router blank. Leave Wi-Fi on.
3. Optional: see if your adapter has a web page. Open `http://192.168.168.55`. [DTECH's serial server manual](https://www.dtechelectronics.com/uploadfile/attachment/a42da54fe9d06afd809aea56f8dff797.pdf) gives `admin` as both the username and password. That manual doesn't name the IOT9031, and it also mentions `192.168.200.200`. If the first address fails, try that one with your Mac set to `192.168.200.10`.

**No web page? That's normal.** Neither address loaded on our IOT9031. Carry on to step 3, which finds the adapter whatever its address is.

## 3. Find it

```
python3 dtech_iot9031.py find
```

This only reads. After a reset, ours was at `192.168.1.200` with its RS232 port **off**.

## 4. Set it up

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

Then plug the adapter into your router or switch, reserve its address in your router, and set the Mac's Ethernet back to **Using DHCP**.

## 5. Home Assistant with a Monoprice 6-zone amp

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
- Reset the adapter again (step 1).

## Security

This setup puts no password on the serial connection. Anyone on your network can use it, so don't open its port to the internet.

## Tests

```
python3 -m unittest discover -s tests
```

## Credits

Message format worked out with help from [CursedHardware/ch912x](https://github.com/CursedHardware/ch912x). For a general CH9121 app with a window, see [CH9121-macOS-GUI](https://github.com/Crazycurly/CH9121-macOS-GUI) (its README is in Chinese; not tested here).

MIT license.
