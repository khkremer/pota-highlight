"""UDP socket for talking to WSJT-X, unicast or multicast."""
import ipaddress
import socket

from .packets import GenericWSJTXPacket


class UdpEndpoint:
    """Listens where WSJT-X sends its packets; replies go back to the sender."""

    def __init__(self, address, port, interface="0.0.0.0", timeout=2.0):
        is_multicast = ipaddress.ip_address(address).is_multicast
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        try:
            # lets other listeners (JTAlert, GridTracker, ...) share the port
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if is_multicast:
                sock.bind(("", port))
                mreq = socket.inet_aton(address) + socket.inet_aton(interface)
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
            else:
                sock.bind((address, port))
            sock.settimeout(timeout)
        except OSError:
            sock.close()
            raise
        self.sock = sock

    @property
    def port(self):
        return self.sock.getsockname()[1]

    def receive(self):
        """Returns (data, addr), or (None, None) when the timeout expires."""
        try:
            return self.sock.recvfrom(GenericWSJTXPacket.MAXIMUM_NETWORK_MESSAGE_SIZE)
        except socket.timeout:
            return None, None

    def send(self, addr, data):
        self.sock.sendto(data, addr)

    def close(self):
        self.sock.close()
