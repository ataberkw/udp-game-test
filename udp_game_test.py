#!/usr/bin/env python3
"""Joins a Luanti game server as one real player and measures UDP packet loss.

    python udp_game_test.py SERVER_ADDRESS [PORT] [--seconds 40]

It speaks the real game protocol: connect, get a peer id, log in, receive the
map and confirm every packet, just as the game app does. Python 3.8 or later,
no extra packages. It always plays exactly one player.

How the loss is measured on this side: the server repeats a packet until our
confirmation arrives. If a confirmation is lost on the way, the same packet
comes again. New packets / all packets = share of our packets that arrived.
"""
import argparse, os, random, socket, struct, sys, time

MAGIC = 0x4F457403
RESEND_AFTER = 0.5
SEQ_START = 65500


class Player:
    def __init__(self, host, port, name):
        self.name, self.peer = name, 0
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
        self.sock.connect((host, port))
        self.sock.settimeout(0.02)
        self.next_in, self.next_out = [SEQ_START] * 3, [SEQ_START] * 3
        self.early = [{}, {}, {}]   # packets that came before their turn
        self.splits = {}
        self.unconfirmed = {}
        self.pos, self.blocks = None, []
        self.sent = self.received = self.reliable = self.repeated = 0
        self.hello = self.refused = self.closed = False

    # Sending
    def raw(self, channel, body):
        try:
            self.sock.send(struct.pack("!IHB", MAGIC, self.peer, channel) + body)
        except OSError:
            return
        self.sent += 1

    def command(self, channel, reliable, number, data=b""):
        body = b"\x01" + struct.pack("!H", number) + data
        if reliable:
            seq = self.next_out[channel]
            self.next_out[channel] = (seq + 1) & 0xFFFF
            body = b"\x03" + struct.pack("!H", seq) + body
            self.unconfirmed[channel, seq] = [time.monotonic(), body]
        self.raw(channel, body)

    # Receiving
    def packet(self, channel, body):
        if not body:
            return
        kind = body[0]
        if kind == 0 and len(body) >= 2:                      # control
            if body[1] == 0 and len(body) >= 4:               # confirmation
                self.unconfirmed.pop((channel, struct.unpack_from("!H", body, 2)[0]), None)
            elif body[1] == 1 and len(body) >= 4 and not self.peer:
                self.peer = struct.unpack_from("!H", body, 2)[0]
            elif body[1] == 3:
                self.closed = True
        elif kind == 1:                                       # one command
            self.handle(body[1:])
        elif kind == 2 and len(body) >= 7:                    # part of a command
            seq, count, index = struct.unpack_from("!HHH", body, 1)
            parts = self.splits.setdefault((channel, seq), {})
            parts[index] = body[7:]
            if len(parts) == count:
                del self.splits[channel, seq]
                self.handle(b"".join(parts[i] for i in range(count)))
        elif kind == 3 and len(body) >= 3:                    # reliable packet
            seq = struct.unpack_from("!H", body, 1)[0]
            self.raw(channel, b"\x00\x00" + body[1:3])        # confirm it
            self.reliable += 1
            ahead = (seq - self.next_in[channel]) & 0xFFFF
            if ahead >= 0x8000 or seq in self.early[channel]:
                self.repeated += 1
                return
            self.early[channel][seq] = body[3:]
            while self.next_in[channel] in self.early[channel]:
                inner = self.early[channel].pop(self.next_in[channel])
                self.next_in[channel] = (self.next_in[channel] + 1) & 0xFFFF
                self.packet(channel, inner)

    def handle(self, message):
        if len(message) < 2:
            return
        number, data = struct.unpack_from("!H", message)[0], message[2:]
        if number == 0x02:      # hello: register with an empty password
            self.hello = True
            self.command(1, True, 0x50, struct.pack("!H", 16) + os.urandom(16)
                         + struct.pack("!H", 256) + os.urandom(256) + b"\x00")
        elif number == 0x03:    # accepted
            self.command(1, True, 0x11, struct.pack("!H", 2) + b"en")
        elif number in (0x0A, 0x35):
            self.refused = True
        elif number == 0x3C:    # media list: act as if everything is cached
            version = b"udp-game-test"
            self.command(1, True, 0x43, bytes([5, 15, 16, 0])
                         + struct.pack("!H", len(version)) + version + struct.pack("!H", 9))
        elif number == 0x34 and len(data) >= 12:
            self.pos = [v / 10 for v in struct.unpack_from("!fff", data)]
        elif number == 0x20:    # map block
            self.blocks.append(data[:6])

    def pump(self, until):
        while time.monotonic() < until:
            try:
                data = self.sock.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                time.sleep(0.01)
                continue
            self.received += 1
            if len(data) >= 8 and struct.unpack_from("!I", data)[0] == MAGIC and data[6] < 3:
                self.packet(data[6], data[7:])

    def tick(self):
        now = time.monotonic()
        for key, item in list(self.unconfirmed.items()):
            if now - item[0] > RESEND_AFTER:
                item[0] = now
                self.raw(key[0], item[1])
        while self.blocks:
            part, self.blocks = self.blocks[:40], self.blocks[40:]
            self.command(2, True, 0x24, bytes([len(part)]) + b"".join(part))
        if self.pos:            # position, ten times per second
            x, y, z = (int(v * 1000) for v in self.pos)
            yaw = int(now * 20) % 360 * 100
            self.command(0, False, 0x23, struct.pack("!iiiiiiiiIBBBff", x, y, z, 0, 0, 0,
                                                     1000, yaw, 0, 100, 8, 0, 0.0, 0.0))


def share(player):
    if not player.reliable:
        return 0
    return 100 * (player.reliable - player.repeated) / player.reliable


def main():
    parser = argparse.ArgumentParser(description="UDP packet loss test with the real game protocol (one player)")
    parser.add_argument("host")
    parser.add_argument("port", nargs="?", type=int, default=29871)
    parser.add_argument("--seconds", type=int, default=40)
    args = parser.parse_args()
    player = Player(args.host, args.port, "Bot%d" % random.randrange(10000, 99999))
    print("Player %s, server %s UDP %d, start %s UTC"
          % (player.name, args.host, args.port, time.strftime("%H:%M:%S", time.gmtime())))
    player.raw(0, b"\x01\x00\x00")   # opens the connection
    start = time.monotonic()
    last_init, last_print, joined, old = 0, start, False, (0, 0, 0)
    step = start
    while time.monotonic() - start < min(args.seconds, 300) and not player.closed:
        step += 0.1
        player.pump(step)
        now = time.monotonic()
        if player.peer and not player.hello and now - last_init > 1:
            name = player.name.encode()
            player.command(1, False, 0x02, struct.pack("!BHHHH", 29, 0, 37, 48, len(name)) + name)
            last_init = now
        player.tick()
        if player.pos and not joined:
            joined = True
            print("Joined the game after %.1f s" % (now - start))
        if now - last_print >= 5:
            span, last_print = now - last_print, now
            print("%3d s: sent %4d/s, received %4d/s, repeated by the server %4d/s"
                  % (now - start, (player.sent - old[0]) / span, (player.received - old[1]) / span,
                     (player.repeated - old[2]) / span), flush=True)
            old = (player.sent, player.received, player.repeated)
    if not player.closed:
        player.raw(0, b"\x00\x03")   # leave
    print()
    if not joined:
        sys.exit("Could not join: %s" % ("the server refused the player" if player.refused else
                                         "no answer from the server"))
    if player.closed:
        print("The server closed the connection.")
    print("Packets sent by this computer:      %d" % player.sent)
    print("Packets received from the server:   %d" % player.received)
    print("Sent again by the server:           %d" % player.repeated)
    print("RESULT: about %.0f%% of our packets reached the server, about %.0f%% were lost"
          % (share(player), 100 - share(player)))


if __name__ == "__main__":
    main()
