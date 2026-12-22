#!/usr/bin/env python3
"""Find and set up a DTECH IOT9031 serial server from a Mac.

  python3 dtech_iot9031.py find
  python3 dtech_iot9031.py setup --ip 192.168.1.50
  python3 dtech_iot9031.py undo

No Windows PC and no extra packages needed. "find" only reads. "setup" turns
on the RS232 port as a TCP server; it shows every change and asks first.
Not affiliated with DTECH or WCH.
"""
import argparse, ipaddress, json, os, re, select, socket, struct, subprocess, sys, time

DEVICE_PORT, REPLY_PORT, DEST = 50000, 60000, "255.255.255.255"
MAGIC = b"CH9121_CFG_FLAG\0"
WRITE, READ, FIND = 0x01, 0x02, 0x04
MODES = {0: "TCP Server", 1: "TCP Client", 2: "UDP Server", 3: "UDP Client"}

# Byte positions in the adapter's 285-byte settings message.
# Every byte that is not listed here is written back exactly as it was read.
IP, GATEWAY, MASK, DHCP = 62, 66, 70, 74
PORT2, PORT1 = 104, 169   # RS232 block, RS485/422 block: index, enabled, mode, random port, local port,
              # target IP, target port, baud, data bits, stop bits, parity
BLOCK = "<BBBBH4sHIBBB"


def run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def interfaces():
    out = []
    for block in re.split(r"\n(?=\S)", run("ifconfig")):
        name = re.match(r"(en\d+):", block)
        mac = re.search(r"ether ([0-9a-f:]{17})", block)
        if name and mac and "status: inactive" not in block and re.search(r"inet \d", block):
            out.append((name.group(1), bytes.fromhex(mac.group(1).replace(":", ""))))
    return out


def open_socket(name):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if hasattr(socket, "SO_REUSEPORT"):
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    if sys.platform == "darwin":
        s.setsockopt(socket.IPPROTO_IP, 25, socket.if_nametoindex(name))
    s.bind(("", REPLY_PORT))
    return s


def message(kind, dev=bytes(6), me=bytes(6)):
    return (MAGIC + bytes([kind]) + dev + me).ljust(285, b"\0")


def exchange(socks, build, want, seconds, dev=None, first_only=False):
    """Send build(mac) on each network port; return {adapter MAC: reply}."""
    replies = {}
    for _ in range(max(1, int(seconds // 2))):
        for s, mac in socks:
            try:
                s.sendto(build(mac), (DEST, DEVICE_PORT))
            except OSError:
                continue
            end = time.time() + 2 / len(socks)
            while time.time() < end:
                for r in select.select([x for x, _ in socks], [], [], 0.1)[0]:
                    data = r.recvfrom(2048)[0]
                    if data.startswith(MAGIC) and len(data) > 23 and data[16] == want \
                            and (dev is None or data[17:23] == dev):
                        replies[data[17:23]] = data
            if replies and first_only:
                return replies
    return replies


def read_settings(socks, dev, seconds=8):
    got = exchange(socks, lambda m: message(READ, dev, m), 0x82, seconds, dev, True)
    data = got.get(dev)
    # 0xcc = 204 bytes of settings, 0x21 = CH9121. Refuse anything else.
    if data and len(data) >= 234 and data[29] == 0xCC and data[30] == 0x21:
        return data
    return None


def dotted(b):
    return ".".join(map(str, b))


def port_info(d, start):
    _, on, mode, _, port, tip, tport, baud, bits, stop, par = struct.unpack_from(BLOCK, d, start)
    return on, mode, port, tip, tport, baud, bits, stop, par


def describe(d):
    on, mode, port, _, _, baud, bits, stop, par = port_info(d, PORT2)
    return [("IP address", dotted(d[IP:IP+4])), ("Mask", dotted(d[MASK:MASK+4])),
            ("Gateway", dotted(d[GATEWAY:GATEWAY+4])), ("DHCP", "on" if d[DHCP] else "off"),
            ("RS232 port", "on" if on else "OFF"), ("Mode", MODES.get(mode, str(mode))),
            ("Listen port", str(port)),
            ("Serial", f"{baud} baud, {bits} data, {stop} stop, "
                       f"{'no parity' if par == 4 else 'parity code %d' % par}")]


def modified(d, ip, mask, gateway, tcp_port, baud):
    d = bytearray(d)
    d[IP:IP+4] = socket.inet_aton(ip)
    d[GATEWAY:GATEWAY+4] = socket.inet_aton(gateway)
    d[MASK:MASK+4] = socket.inet_aton(mask)
    d[DHCP] = 0
    idx, _, _, _, _, tip, tport, *_ = struct.unpack_from(BLOCK, d, PORT2)
    struct.pack_into(BLOCK, d, PORT2, idx, 1, 0, 0, tcp_port, tip, tport, baud, 8, 1, 4)
    return bytes(d)


def address_taken(ip, dev):
    """True if some other device already answers at this address."""
    run("ping", "-c", "2", "-t" if sys.platform == "darwin" else "-W", "2", ip)
    m = re.search(r" at ([0-9a-f:]+:[0-9a-f:]+)", run("arp", "-n", ip))
    return bool(m) and bytes(int(x, 16) for x in m.group(1).split(":")) != dev


def backup_path(dev):
    return os.path.expanduser(f"~/dtech_backup_{dev.hex()}.json")


def default_gateway(network):
    """The Mac's own router if it is on the adapter's new network, else None."""
    m = re.search(r"gateway: (\S+)", run("route", "-n", "get", "default"))
    try:
        return m.group(1) if m and ipaddress.ip_address(m.group(1)) in network else None
    except ValueError:
        return None


def ip_type(text):
    return str(ipaddress.IPv4Address(text))


def parse_args():
    p = argparse.ArgumentParser(description="Find and set up a DTECH IOT9031 from a Mac.")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("find", help="find adapters and show their settings (read only)")
    s = sub.add_parser("setup", help="turn on RS232 as a TCP server")
    s.add_argument("--ip", required=True, type=ip_type, help="new address for the adapter")
    s.add_argument("--mask", default="255.255.255.0", type=ip_type)
    s.add_argument("--gateway", type=ip_type, help="your router (found automatically if possible)")
    s.add_argument("--port", default=8222, type=int, help="TCP port (default 8222)")
    s.add_argument("--baud", default=9600, type=int, help="serial speed (default 9600)")
    sub.add_parser("undo", help="put back the settings saved before the first setup")
    a = p.parse_args()
    if a.command == "setup":
        if not 1 <= a.port <= 65535:
            p.error("--port must be 1 to 65535")
        if not 300 <= a.baud <= 921600:
            p.error("--baud must be 300 to 921600")
    return a


def show(dev, data):
    print(f"\nAdapter {dev.hex(':')}")
    for label, value in describe(data):
        print(f"  {label:12} {value}")
    on, mode, port, tip, tport, baud, *_ = port_info(data, PORT1)
    print(f"  {'RS485/422':12} {'on' if on else 'OFF'}, {MODES.get(mode, mode)}, "
          f"port {port}, {baud} baud, target {dotted(tip)}:{tport}")


def main():
    args = parse_args()
    socks = []
    for name, mac in interfaces():
        try:
            socks.append((open_socket(name), mac))
        except OSError as e:
            print(f"Could not use {name}: {e}")
    if not socks:
        sys.exit("No usable network port. Check the cable and the adapter's power.")
    print("Looking for the adapter...")
    found = list(exchange(socks, lambda m: message(FIND), 0x84, 6))

    if args.command == "find":
        if not found:
            sys.exit("Nothing answered. Check the power, cable, VPN and firewall.")
        for dev in found:
            data = read_settings(socks, dev)
            show(dev, data) if data else print(f"\nAdapter {dev.hex(':')}: couldn't read settings")
        return

    if len(found) != 1:
        sys.exit(f"Expected one adapter but found {len(found)}. Nothing was changed.")
    dev = found[0]
    backup = backup_path(dev)
    old = read_settings(socks, dev)
    if not old:
        sys.exit("Couldn't read its settings safely. Nothing was changed.")

    if args.command == "undo":
        if not os.path.exists(backup):
            sys.exit(f"No backup found at {backup}. Nothing was changed.")
        with open(backup) as f:
            new = bytes.fromhex(json.load(f)["settings"])
    else:
        network = ipaddress.ip_network(f"{args.ip}/{args.mask}", strict=False)
        gateway = args.gateway or default_gateway(network)
        if not gateway:
            sys.exit("Couldn't work out your router's address. Add --gateway. Nothing was changed.")
        if address_taken(args.ip, dev):
            sys.exit(f"Another device is already using {args.ip}. Nothing was changed.")
        new = modified(old, args.ip, args.mask, gateway, args.port, args.baud)

    print(f"\nAdapter {dev.hex(':')}\n")
    print(f"  {'':12} {'NOW':38} AFTER")
    for (label, a), (_, b) in zip(describe(old), describe(new)):
        print(f"  {label:12} {a:38} {b}{'' if a == b else '   <-- change'}")
    if describe(old) == describe(new):
        sys.exit("\nAlready set up this way. Nothing to change.")
    if input("\nType yes to save these to the adapter: ").strip().lower() != "yes":
        sys.exit("Nothing was changed.")

    if args.command == "setup" and not os.path.exists(backup):
        with open(backup, "w") as f:
            json.dump({"mac": dev.hex(":"), "settings": old.hex()}, f)
        print(f"Old settings saved in {backup}")

    def write(mac):
        p = MAGIC + bytes([WRITE]) + dev + mac + new[29:]
        return p[:285].ljust(285, b"\0")

    print("Saving...")
    acked = exchange(socks, write, 0x81, 4, dev, True)
    time.sleep(4)  # it restarts after saving
    now = read_settings(socks, dev, 16)
    if now and describe(now) == describe(new):
        print("\nSUCCESS: read back from the adapter and every setting matches.")
    elif now:
        print("\nNOT SAVED: the adapter still reports:")
        for label, v in describe(now):
            print(f"  {label:12} {v}")
    else:
        print("\nUNCLEAR: the adapter "
              + ("accepted the settings but" if acked else "didn't confirm, and")
              + " isn't answering yet. Wait 30 seconds and run this again to check.")


if __name__ == "__main__":
    main()
