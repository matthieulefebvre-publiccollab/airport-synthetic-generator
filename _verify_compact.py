import random
import re

from nas.generator import build_timeline

xml = build_timeline(random.Random(1337), 1)[0][0][2]
print("newlines:", xml.count("\n"))
print("has FlightMessageType:", "FlightMessageType" in xml)
print("timestamp:", re.search(r'timestamp="([^"]+)"', xml).group(1))
print("gufi:", re.search(r'<gufi codeSpace="urn:uuid">([^<]+)</gufi>', xml).group(1))
print("callsign:", re.search(r'aircraftIdentification="([^"]+)"', xml).group(1))
pos = re.search(r"<pos>([^<]+)</pos>", xml)
print("pos sample:", pos.group(1) if pos else "none")
print("head:", xml[:160])
