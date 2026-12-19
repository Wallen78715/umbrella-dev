"""THE KERNEL'S SIDE OF A PROCESS BOUNDARY. A RemotePeer is a kernel handler that reaches a peer running in another OS
process over a local socket (length-prefixed JSON frames). Every request is SIGNED by the kernel's key. The boundary
forces one distinction the in-process labs could blur:
  * NOTHING WAS SENT (no socket, connection refused)  -> PeerUnreachable -> the kernel records FAILED;
  * SENT, THEN NO REPLY (EOF, reset, deadline, a reply for another request) -> TimeoutError -> OUTCOME_UNKNOWN,
    because the peer may have acted. It is resolved by the peer's idempotent status query, or by a human -- never by
    a blind retry."""
import json
import socket
import struct

from ..attest import signing as SG

MAX_FRAME = 256 * 1024


class PeerUnreachable(RuntimeError):
    """Nothing was sent: the peer cannot have acted."""


def send_frame(sock, obj):
    data = json.dumps(obj, sort_keys=True).encode()
    sock.sendall(struct.pack(">I", len(data)) + data)


def _recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def recv_frame(sock):
    head = _recv_exact(sock, 4)
    if head is None:
        return None
    n = struct.unpack(">I", head)[0]
    if n > MAX_FRAME:
        raise ValueError("FRAME_TOO_LARGE: %d bytes" % n)
    body = _recv_exact(sock, n)
    return None if body is None else json.loads(body)


def exchange(sock_path, frame, deadline=2.0):
    """One frame out, one frame back (a raw client, used by tests and by status queries)."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(deadline)
        s.connect(sock_path)
        send_frame(s, frame)
        return recv_frame(s)


class RemotePeer:
    wants_request_id = True                                                  # the kernel passes "<mission>:<step>" as the request id

    def __init__(self, sock_path, key, deadline=2.0):
        self.sock_path, self.key, self.deadline, self.connects = sock_path, key, deadline, 0

    def __call__(self, action, resource, purpose, request_id=None):
        frame = SG.sign({"type": "EXECUTE", "requestId": request_id, "action": action, "resource": resource, "purpose": purpose}, self.key)
        self.connects += 1
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        with s:
            s.settimeout(self.deadline)
            try:
                s.connect(self.sock_path)
            except OSError as e:
                raise PeerUnreachable("PEER_UNREACHABLE: nothing was sent (%s)" % type(e).__name__)
            try:
                send_frame(s, frame)
            except OSError as e:
                raise TimeoutError("SENT_UNCERTAIN: the request may have been read (%s)" % type(e).__name__)
            try:
                resp = recv_frame(s)
            except (OSError, ValueError) as e:
                raise TimeoutError("SENT_NO_REPLY: %s" % type(e).__name__)
        if resp is None:
            raise TimeoutError("SENT_NO_REPLY: connection closed")
        if resp.get("requestId") != request_id:
            raise TimeoutError("SENT_MISBOUND_REPLY: a reply for %s" % resp.get("requestId"))
        return {k: v for k, v in resp.items() if k != "requestId"}

    def status(self, request_id):
        """The peer's idempotent status: DONE, NOT_DONE, or None when the peer cannot answer."""
        try:
            r = exchange(self.sock_path, SG.sign({"type": "STATUS", "requestId": request_id}, self.key), self.deadline)   # status is signed too
        except OSError:
            return None
        return (r or {}).get("status")
