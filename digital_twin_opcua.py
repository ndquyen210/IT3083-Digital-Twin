# IT3083 • Chỉ dùng cho mô phỏng trong mạng Host-only cách ly.
import os
from asyncua import ua

URL = os.getenv("TWIN_URL", "opc.tcp://192.168.56.101:4840/motor/")
URI = "urn:it3083:simulator"
from asyncua.sync import Client
import time


def write_load(sid, reduce, created):
    try:
        with Client(URL, timeout=3) as opc:
            ns = opc.get_namespace_index(URI)
            node = opc.get_node(ua.NodeId("Reduce_" + sid, ns))
            if time.monotonic() - created > 4:
                return
            node.write_value(reduce, ua.VariantType.Boolean)
            if node.read_value() != reduce:
                raise RuntimeError("Sai gia tri doc lai")
            print("OPC UA da ghi:", "GIAM TAI" if reduce else "KHOI PHUC")
    except Exception as exc:
        print("Loi OPC UA, kiem tra IP va cong 4840:", exc)


def target(model, reduced, actual, error, status):
    if model.alarm:
        return True
    if reduced and status == "NORMAL" and actual <= 58 and error <= 3:
        return False
    return reduced


if __name__ == "__main__":
    from digital_twin import main

    main(opc=True)
