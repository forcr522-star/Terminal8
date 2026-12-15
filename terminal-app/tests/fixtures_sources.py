"""Contoh respons berformat RESMI untuk sumber baru (tanpa jaringan): Pizza Index (PizzINT), NASA EONET, GDACS, NOAA SWPC,
IODA, CISA KEV, travel advisory AS (RSS), FAA NAS status (XML), Crypto Fear & Greed, dan 11 sumber CCTV resmi + OSM.

Dipakai tests/test_world_sources.py (uji pengurai) dan tests/mockworld.py (server uji UI). Waktu relatif terhadap `now`
supaya data selalu "segar". Bentuk respons mengikuti dokumentasi/contoh publik masing-masing sumber.
"""
import struct
import time
import zlib
from datetime import datetime, timezone


def iso(ts, z=True):
    s = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    return s + ("Z" if z else "")


def rfc822(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")


# ---------------------------------------------------------------- PizzINT
def pizza(now=None, spike=True):
    now = time.time() if now is None else now
    pct = [245, 190, 160, 120, 60, None] if spike else [95, 110, 102, 80, 70, None]

    def v(i, name, p, pop, closed=False, fresh="fresh", ago=600):
        return dict(place_id=f"ChIJmock{i}", name=name, address=f"{100 + i} Mock St, Arlington, VA", current_popularity=pop,
                    percentage_of_usual=p, data_source="popular_times", recorded_at=iso(now - ago), data_freshness=fresh, is_closed_now=closed)
    return dict(success=True, data=[
        v(1, "Extreme Pizza", pct[0], 88), v(2, "District Pizza Palace", pct[1], 74), v(3, "We, The Pizza", pct[2], 61),
        v(4, "Pizzato Pizza", pct[3], 40), v(5, "Domino's Pizza", pct[4], 22, closed=True),
        v(6, "Papa Johns Pizza", pct[5], None),
        v(7, "Data Lama Pizza", 400, 99, fresh="stale", ago=9 * 3600),          # basi -> tidak dihitung
        dict(name="", percentage_of_usual=300),                                    # rusak -> dibuang
    ])


def pizza_nolive(now=None):
    """Bentuk respons NYATA PizzINT saat sumber tidak punya angka keramaian live (dicek 9 Des 2026, 11:10 ET): semua gerai
    'buka' & 'fresh', tetapi current_popularity / percentage_of_usual = null, data_source 'none'; address = tautan Google Maps;
    cap waktu bergaya '...41.016Z' dan sparkline '...27.72+00:00' (pecahan 2 digit); ada baseline_popular_times per hari."""
    now = time.time() if now is None else now
    at = datetime.fromtimestamp(now - 290, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + ".016Z"
    names = ["Extreme Pizza", "District Pizza Palace", "We, The Pizza", "Papa Johns Pizza", "Pizzato Pizza", "Domino's Pizza (Pentagon Closest)"]

    def v(i, name):
        spark = [dict(place_id=f"ChIJmock{i}", current_popularity=None,
                      recorded_at=datetime.fromtimestamp(now - k * 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + ".72+00:00")
                 for k in range(24, 0, -1)]
        base = {str(d): [dict(hour=hh, popularity=0 if hh < 11 else 30 + (hh * 7 + i) % 40) for hh in range(6, 24)] for d in range(7)}
        return dict(place_id=f"ChIJmock{i}", name=name, current_popularity=None, percentage_of_usual=None, is_spike=False,
                    spike_magnitude=None, data_source="none", recorded_at=at, data_freshness="fresh", is_closed_now=False,
                    address=f"https://www.google.com/maps/place/Mock+{i}/@38.86,-77.05,17z/data=mock", sparkline_24h=spark,
                    baseline_popular_times=base)
    return dict(success=True, data=[v(i + 1, n) for i, n in enumerate(names)], events=[], overall_index=0, defcon_level=5,
                defcon_details=dict(open_places=0, total_places=6, reason="quiet"), active_spikes=0, has_active_spikes=False,
                timestamp=at, method="serverless", data_freshness="fresh")


# ---------------------------------------------------------------- NASA EONET v3
def eonet(now=None):
    now = time.time() if now is None else now
    return dict(title="EONET Events", events=[
        dict(id="EONET_9001", title="Wildfire near Mock Valley, California", categories=[dict(id="wildfires", title="Wildfires")],
             sources=[dict(id="InciWeb", url="https://inciweb.wildfire.gov/incident/mock")], closed=None,
             geometry=[dict(magnitudeValue=12000, magnitudeUnit="acres", date=iso(now - 30 * 3600), type="Point", coordinates=[-120.1, 38.4]),
                       dict(magnitudeValue=18500, magnitudeUnit="acres", date=iso(now - 5 * 3600), type="Point", coordinates=[-120.0, 38.5])]),
        dict(id="EONET_9002", title="Tropical Storm Mock", categories=[dict(id="severeStorms", title="Severe Storms")],
             sources=[dict(id="JTWC", url="https://www.metoc.navy.mil/jtwc/mock")], closed=None,
             geometry=[dict(magnitudeValue=55, magnitudeUnit="kts", date=iso(now - 3 * 3600), type="Point", coordinates=[128.5, 18.2])]),
        dict(id="EONET_9003", title="Mock Volcano, Indonesia", categories=[dict(id="volcanoes", title="Volcanoes")],
             sources=[dict(id="SIVolcano", url="https://volcano.si.edu/mock")], closed=None,
             geometry=[dict(date=iso(now - 50 * 3600), type="Polygon", coordinates=[[[110.4, -7.5], [110.5, -7.5], [110.5, -7.6], [110.4, -7.6], [110.4, -7.5]]])]),
        dict(id="EONET_9004", title="Old wildfire (stale)", categories=[dict(id="wildfires", title="Wildfires")], sources=[],
             geometry=[dict(date=iso(now - 10 * 86400), type="Point", coordinates=[20.0, 40.0])]),                  # > 72 jam -> dibuang
        dict(id="EONET_9005", title="Earthquake (dari USGS)", categories=[dict(id="earthquakes", title="Earthquakes")], sources=[],
             geometry=[dict(date=iso(now - 3600), type="Point", coordinates=[140.0, 35.0])]),                       # gempa -> dibuang
        dict(id="EONET_9006", title="Broken", categories=[], geometry=[]),                                            # rusak
    ])


# ---------------------------------------------------------------- GDACS (MAP, satu jenis per permintaan)
def gdacs(eventtype, now=None):
    now = time.time() if now is None else now

    def f(eid, name, lvl, lon, lat, country, sev, ago_h, cur="true", geom="Point"):
        g = dict(type="Point", coordinates=[lon, lat]) if geom == "Point" else dict(type="Polygon", coordinates=[[[lon, lat], [lon + 1, lat], [lon, lat + 1], [lon, lat]]])
        return dict(type="Feature", geometry=g, properties=dict(
            eventtype=eventtype, eventid=eid, episodeid=1, name=name, eventname=name, alertlevel=lvl, alertscore=2, country=country,
            fromdate=iso(now - ago_h * 3600, z=False), todate=iso(now - 600, z=False), iscurrent=cur,
            url=dict(report=f"https://www.gdacs.org/report.aspx?eventid={eid}&eventtype={eventtype}", details="https://www.gdacs.org/mock"),
            severitydata=dict(severity=1, severitytext=sev, severityunit="")))
    data = {
        "TC": [f(1001, "Tropical Cyclone MOCKA-26", "Red", 121.8, 20.6, "Taiwan, Philippines", "Category 4 (220 km/h)", 20),
               f(1001, "Tropical Cyclone MOCKA-26", "Red", 121.8, 20.6, "Taiwan, Philippines", "cone", 20, geom="Polygon")],
        "FL": [f(2001, "Flood in Bangladesh", "Orange", 90.4, 23.8, "Bangladesh", "Magnitude 2", 40)],
        "EQ": [f(3001, "Earthquake in Japan", "Green", 141.0, 37.5, "Japan", "Magnitude 5.9M, Depth:10km", 6)],
        "VO": [f(4001, "Mock Volcano", "Orange", 15.0, 37.75, "Italy", "VEI 2", 12),
               f(4002, "Ended Volcano", "Orange", 15.0, 37.75, "Italy", "VEI 1", 300, cur="false")],
        "DR": [],
        "WF": [f(6001, "Forest fire in Greece", "Green", 23.7, 38.0, "Greece", "1000 ha", 10)],
    }
    return dict(type="FeatureCollection", features=data.get(eventtype, []))


def swpc():
    return {"-1": {"DateStamp": "2026-12-08", "TimeStamp": "00:00:00", "R": {"Scale": "1", "Text": "minor", "MinorProb": None, "MajorProb": None},
                   "S": {"Scale": "0", "Text": "none", "Prob": None}, "G": {"Scale": "3", "Text": "strong"}},
            "0": {"DateStamp": "2026-12-09", "TimeStamp": "06:00:00", "R": {"Scale": "0", "Text": "none", "MinorProb": None, "MajorProb": None},
                  "S": {"Scale": "0", "Text": "none", "Prob": None}, "G": {"Scale": "2", "Text": "moderate"}},
            "1": {"DateStamp": "2026-12-10", "R": {"Scale": None, "Text": None, "MinorProb": "35", "MajorProb": "5"},
                  "S": {"Scale": None, "Text": None, "Prob": "5"}, "G": {"Scale": "1", "Text": "minor"}},
            "2": {"DateStamp": "2026-12-11", "R": {"MinorProb": "30", "MajorProb": "5"}, "S": {"Prob": "1"}, "G": {"Scale": "0", "Text": "none"}}}


# ---------------------------------------------------------------- IODA & CISA KEV
def ioda():
    def e(cc, name, overall, ev, bgp=None):
        return dict(scores=dict(overall=overall, **({"bgp": bgp} if bgp else {}), **{"ping-slash24": overall * .6}), event_cnt=ev,
                    entity=dict(type="country", code=cc, name=name, attrs=dict(fqid=f"geo.netacuity.XX.{cc}")))
    return dict(type="outages.summary", error=None, data=[
        e("IR", "Iran", 420000, 6, bgp=380000), e("SY", "Syria", 56000, 2), e("PK", "Pakistan", 3200, 1),
        dict(scores=dict(overall=999), entity=dict(type="region", code="1234", name="Region X")),            # bukan negara -> dibuang
        dict(scores=dict(overall=0), entity=dict(type="country", code="FR", name="France"))])                  # skor 0 -> dibuang


def kev(now=None):
    now = time.time() if now is None else now
    d = lambda days: datetime.fromtimestamp(now - days * 86400, timezone.utc).strftime("%Y-%m-%d")
    return dict(title="CISA Catalog of Known Exploited Vulnerabilities", catalogVersion="2026.12.09", dateReleased=iso(now), count=4, vulnerabilities=[
        dict(cveID="CVE-2026-1111", vendorProject="Microsoft", product="Windows", vulnerabilityName="Microsoft Windows Mock Privilege Escalation",
             dateAdded=d(1), shortDescription="mock", requiredAction="apply", dueDate=d(-20), knownRansomwareCampaignUse="Known", notes="", cwes=["CWE-269"]),
        dict(cveID="CVE-2026-2222", vendorProject="Fortinet", product="FortiOS", vulnerabilityName="Fortinet FortiOS Mock RCE",
             dateAdded=d(3), shortDescription="mock", requiredAction="apply", dueDate=d(-18), knownRansomwareCampaignUse="Unknown", notes="", cwes=[]),
        dict(cveID="CVE-2025-3333", vendorProject="Cisco", product="IOS XE", vulnerabilityName="Cisco IOS XE Mock",
             dateAdded=d(90), shortDescription="lama", requiredAction="apply", dueDate=d(60), knownRansomwareCampaignUse="Unknown", notes="", cwes=[]),
        dict(cveID="BAD-ID", vendorProject="X", dateAdded=d(1))])


# ---------------------------------------------------------------- travel advisory AS (RSS) & FAA (XML) & Fear & Greed
def advisory_rss(now=None, iran_level=4):
    now = time.time() if now is None else now
    items = [("Iran", iran_level, 2), ("Afghanistan", 4, 40), ("Mexico", 2, 9), ("Japan", 1, 120), ("Israel, the West Bank and Gaza", 3, 1),
             ("Burma (Myanmar)", 4, 30)]
    lab = {1: "Exercise Normal Precautions", 2: "Exercise Increased Caution", 3: "Reconsider Travel", 4: "Do Not Travel"}
    body = "".join(f"<item><title>{c} - Level {lv}: {lab[lv]}</title><link>https://travel.state.gov/content/travel/en/traveladvisories/mock{i}.html</link>"
                   f"<pubDate>{rfc822(now - ago * 86400)}</pubDate><description>mock</description></item>" for i, (c, lv, ago) in enumerate(items))
    body += "<item><title>Worldwide Caution</title><link>https://travel.state.gov/x.html</link></item>"     # tanpa level -> dilewati
    return f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>travel.state.gov: Travel Advisories</title>{body}</channel></rss>'


def faa_xml():
    return """<?xml version="1.0" encoding="UTF-8"?>
<AIRPORT_STATUS_INFORMATION><Update_Time>Tue Dec 9 01:20:00 2026 GMT</Update_Time>
<Delay_type><Name>Ground Delay Programs</Name><Ground_Delay_List><Ground_Delay><ARPT>SFO</ARPT><Reason>low ceilings</Reason><Avg>1 hour and 12 minutes</Avg><Max>2 hours and 5 minutes</Max></Ground_Delay></Ground_Delay_List></Delay_type>
<Delay_type><Name>Ground Stops</Name><Ground_Stop_List><Program><ARPT>JFK</ARPT><Reason>thunderstorms</Reason><End_Time>2:30 am EST</End_Time></Program></Ground_Stop_List></Delay_type>
<Delay_type><Name>Arrival/Departure Delay Info</Name><Arrival_Departure_Delay_List><Delay><ARPT>ORD</ARPT><Reason>VOL:Volume</Reason><Arrival_Departure Type="Departure"><Min>16 minutes</Min><Max>30 minutes</Max><Trend>Increasing</Trend></Arrival_Departure></Delay></Arrival_Departure_Delay_List></Delay_type>
<Delay_type><Name>Airport Closures</Name><Airport_Closure_List><Airport><ARPT>LAX</ARPT><Reason>!LAX 12/001 LAX AD AP CLSD TO NON SKED TRANSIENT GA ACFT</Reason><Start>Dec 01</Start><Reopen>Dec 31</Reopen></Airport><Airport><ARPT>BOS</ARPT><Reason>snow removal</Reason><Start>Dec 09</Start><Reopen>Dec 09 at 06:00 UTC</Reopen></Airport></Airport_Closure_List></Delay_type>
</AIRPORT_STATUS_INFORMATION>"""


def fng(now=None):
    now = time.time() if now is None else now
    vals = [72, 64, 55, 50, 47, 44, 40, 38, 33, 28]          # terbaru dulu (seperti API)
    lab = lambda v: "Extreme Fear" if v < 25 else "Fear" if v < 45 else "Neutral" if v <= 55 else "Greed" if v <= 75 else "Extreme Greed"
    return dict(name="Fear and Greed Index", metadata=dict(error=None),
                data=[dict(value=str(v), value_classification=lab(v), timestamp=str(int(now - i * 86400)), time_until_update="3600")
                      for i, v in enumerate(vals)])


# ---------------------------------------------------------------- CCTV resmi
def tfl():
    def p(i, name, lat, lon, avail="true"):
        return {"$type": "Tfl.Api.Presentation.Entities.Place, Tfl.Api.Presentation.Entities", "id": f"JamCams_00001.0{i:04d}",
                "commonName": name, "placeType": "JamCam", "lat": lat, "lon": lon, "additionalProperties": [
                    dict(category="payload", key="available", sourceSystemKey="JamCams", value=avail),
                    dict(category="payload", key="imageUrl", sourceSystemKey="JamCams", value=f"https://s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.uk/00001.0{i:04d}.jpg"),
                    dict(category="payload", key="videoUrl", sourceSystemKey="JamCams", value=f"https://s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.uk/00001.0{i:04d}.mp4"),
                    dict(category="cameraView", key="view", sourceSystemKey="JamCams", value=name)]}
    bad = p(9, "Evil", 51.5, -0.1)
    bad["additionalProperties"][1]["value"] = "https://evil.example.com/x.jpg"               # host bukan resmi -> ditolak
    return [p(1, "Tower Bridge Rd / Tooley St", 51.5025, -0.0754), p(2, "Westminster Bridge", 51.5008, -0.1218),
            p(3, "A12 Blackwall Tunnel App", 51.5106, -0.0004), p(4, "Off", 51.49, -0.2, avail="false"), bad]


def sg(now=None):
    now = time.time() if now is None else now
    return dict(items=[dict(timestamp=iso(now), cameras=[
        dict(timestamp=iso(now), image=f"https://images.data.gov.sg/api/traffic-images/2026/12/mock{c}.jpg",
             location=dict(latitude=lat, longitude=lon), camera_id=str(c), image_metadata=dict(height=240, width=320, md5="x"))
        for c, lat, lon in ((1001, 1.29531, 103.87115), (1002, 1.31954, 103.87857), (4703, 1.34841, 103.63575))])], api_info=dict(status="healthy"))


def fi():
    def f(sid, name, lon, lat, status="GATHERING"):
        return dict(type="Feature", id=sid, geometry=dict(type="Point", coordinates=[lon, lat, 0.0]),
                    properties=dict(id=sid, name=name, collectionStatus=status, state=None, dataUpdatedTime="2026-12-09T01:00:00Z",
                                    presets=[dict(id=sid + "01", inCollection=True), dict(id=sid + "02", inCollection=True)]))
    return dict(type="FeatureCollection", features=[f("C01503", "Tie 51 Inkoo", 23.99, 60.05), f("C04507", "Vt 4 Oulu", 25.47, 65.01),
                                                    f("C09999", "Removed", 25.0, 61.0, "REMOVED_PERMANENTLY")])


def hk():
    rows = [("H109F", "Hong Kong Island", "Central & Western", "Connaught Road Central near Exchange Square", 22.2838, 114.1581),
            ("K409F", "Kowloon", "Yau Tsim Mong", "Gascoigne Road Flyover", 22.3047, 114.1735)]
    body = "".join(f"<image><key>{k}</key><region>{r}</region><district>{d.replace('&', '&amp;')}</district><description>{ds}</description>"
                   f"<easting>833000</easting><northing>815000</northing><latitude>{la}</latitude><longitude>{lo}</longitude>"
                   f"<url>https://tdcctv.data.one.gov.hk/{k}.JPG</url></image>" for k, r, d, ds, la, lo in rows)
    return f'<?xml version="1.0" encoding="UTF-8"?><image-list>{body}</image-list>'


def nyc():
    return [dict(id="1ac7e4b9-mock-0001", name="5 Ave @ 42 St", latitude=40.7531, longitude=-73.9811, area="Manhattan", isOnline="true",
                 imageUrl="https://webcams.nyctmc.org/api/cameras/1ac7e4b9-mock-0001/image"),
            dict(id="1ac7e4b9-mock-0002", name="FDR Dr @ 34 St", latitude=40.7440, longitude=-73.9716, area="Manhattan", isOnline="false",
                 imageUrl="https://webcams.nyctmc.org/api/cameras/1ac7e4b9-mock-0002/image")]


def caltrans(d):
    if d != 7:
        return dict(data=[])
    return dict(data=[dict(cctv=dict(index="1", recordTimestamp=dict(recordDate="2026-12-09", recordTime="01:00:00"),
                                     location=dict(district="7", locationName="I-405 : Sunset Blvd", nearbyPlace="Los Angeles", longitude="-118.4730",
                                                   latitude="34.0700", elevation="100", direction="North", county="Los Angeles", route="I-405"),
                                     inService="true", imageData=dict(imageDescription="", streamingVideoURL="https://wzmedia.dot.ca.gov/D7/CCTV-mock.stream/playlist.m3u8",
                                                                      static=dict(currentImageUpdateFrequency="1", currentImageURL="https://cwwp2.dot.ca.gov/data/d7/cctv/image/mock/mock.jpg")))),
                      dict(cctv=dict(index="2", location=dict(district="7", locationName="Out", latitude="34.1", longitude="-118.3"), inService="false",
                                     imageData=dict(static=dict(currentImageURL="https://cwwp2.dot.ca.gov/data/d7/cctv/image/x/x.jpg"))))])


def bc():
    return dict(webcams=[dict(id=2, camName="Hwy 1 at Brunette Ave", caption="Looking east", region=dict(group="Lower Mainland", name="Coquitlam"),
                              location=dict(latitude=49.2389, longitude=-122.8913, elevation=50), isOn=True, shouldAppear=True,
                              links=dict(imageDisplay="https://images.drivebc.ca/bchighwaycam/pub/cameras/2.jpg")),
                         dict(id=3, camName="Off", location=dict(latitude=49.0, longitude=-123.0), isOn=False, shouldAppear=True, links={})])


def ibi511(prov):
    host = "511on.ca" if prov == "on" else "511.alberta.ca"
    lat, lon = (43.6532, -79.3832) if prov == "on" else (51.0447, -114.0719)
    return [dict(Id=101, Source="MTO", SourceId="x", Roadway="Hwy 401", Direction="East", Location="Hwy 401 near Yonge St", Latitude=lat, Longitude=lon,
                 Views=[dict(Id=5001, Url=f"https://{host}/map/Cctv/5001", Status="Enabled", Description="East")]),
            dict(Id=102, Roadway="Hwy 2", Location="Disabled cam", Latitude=lat + .1, Longitude=lon + .1, Views=[dict(Id=5002, Url=f"https://{host}/map/Cctv/5002", Status="Disabled")])]


def nz():
    return """<?xml version="1.0" encoding="UTF-8"?><response xmlns="https://infoconnect1.highwayinfo.govt.nz/schemas/camera2">
<camera><id>20</id><name>Harbour Bridge</name><description>Auckland Harbour Bridge northbound</description><imageUrl>https://www.trafficnz.info/camera/20.jpg</imageUrl>
<lat>-36.8317</lat><lon>174.7462</lon><offline>false</offline><underMaintenance>false</underMaintenance></camera>
<camera><id>21</id><name>Offline</name><imageUrl>https://www.trafficnz.info/camera/21.jpg</imageUrl><lat>-36.9</lat><lon>174.8</lon><offline>true</offline></camera>
</response>"""


def autobahn_roads():
    return dict(roads=["A1", "A3", "A 9/../x"])


def autobahn_cams(road):
    if road != "A3":
        return dict(webcam=[])
    return dict(webcam=[dict(identifier="V0VCQ0FNX19OUldfX0Ex", title="A3 | Köln-Ost", subtitle="Richtung Frankfurt", coordinate=dict(lat="50.9480", long="7.0410"),
                             imageurl="https://webcam.autobahn.de/mock/a3_koeln.jpg", linkurl="https://www.autobahn.de/mock", operator="Autobahn GmbH")])


def overpass():
    return dict(elements=[
        dict(type="node", id=111, lat=46.5580, lon=7.9850, tags={"tourism": "viewpoint", "name": "Jungfraujoch webcam", "contact:webcam": "https://www.jungfrau.ch/en-gb/live/webcams/"}),
        dict(type="node", id=112, lat=46.60, lon=8.00, tags={"surveillance": "webcam", "contact:webcam": "http://192.168.1.20:8080/view/index.shtml"}),   # IP/perangkat -> ditolak
        dict(type="node", id=113, lat=46.61, lon=8.01, tags={"webcam": "http://www.insecam.org/en/view/1/"}),                                          # agregator kamera tak-terlindungi
        dict(type="node", id=114, lat=46.62, lon=8.02, tags={"name": "tanpa tautan"})])


# ---------------------------------------------------------------- gambar CCTV tiruan (PNG kecil, tanpa dependensi)
def png(w=320, h=180, seed=0):
    rows = []
    for y in range(h):
        row = bytearray([0])
        for x in range(w):
            sky = y < h * .42
            r = 20 + (seed * 37 + x // 9) % 30 if sky else 40 + (y * 3 + seed) % 25
            g = 40 + (y // 3) % 40 if sky else 44
            b = 90 + (x // 5 + seed * 11) % 60 if sky else 52
            if not sky and abs((x - w / 2) - (y - h * .42) * 1.6) < 3:       # marka jalan
                r, g, b = 230, 210, 120
            row += bytes((r, g, b))
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows), 6)

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")


# ---------------------------------------------------------------- katalog CCTV tiruan yang rapat (server uji UI)
# (sumber, n, [(lat, lon, sebaran_lat, sebaran_lon), ...]) -> kamera tersebar di wilayah nyata sumber itu
_CCTV_AREAS = {
    "tfl": (60, [(51.507, -0.128, .14, .28)]),
    "sg": (40, [(1.352, 103.82, .09, .17)]),
    "fi": (50, [(60.2, 24.9, .4, 1.2), (61.5, 23.8, .5, 1.0), (65.0, 25.5, .6, 1.2), (62.9, 27.7, .5, 1.0)]),
    "hk": (30, [(22.32, 114.17, .06, .1)]),
    "nyc": (60, [(40.73, -73.95, .1, .13)]),
    "ca": (80, [(34.05, -118.25, .25, .4), (37.77, -122.42, .2, .25), (38.58, -121.49, .2, .3), (32.72, -117.16, .12, .15)]),
    "bc": (40, [(49.25, -123.0, .2, .4), (50.7, -120.3, .4, .8), (49.9, -119.5, .3, .5)]),
    "on": (50, [(43.7, -79.4, .15, .3), (45.42, -75.7, .1, .2), (43.25, -79.87, .08, .15)]),
    "ab": (30, [(51.05, -114.07, .12, .2), (53.55, -113.49, .12, .2)]),
    "nz": (40, [(-36.85, 174.76, .15, .2), (-41.29, 174.78, .1, .15), (-43.53, 172.63, .12, .2)]),
    "de": (80, [(50.95, 7.0, .5, .8), (48.14, 11.58, .4, .6), (52.52, 13.4, .4, .5), (50.11, 8.68, .3, .5), (53.55, 9.99, .3, .4)]),
}
_IMG = {"tfl": "https://s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.uk/{nid}.jpg", "sg": "https://images.data.gov.sg/api/traffic-images/mock/{nid}.jpg",
        "fi": "https://weathercam.digitraffic.fi/{nid}.jpg", "hk": "https://tdcctv.data.one.gov.hk/{nid}.JPG",
        "nyc": "https://webcams.nyctmc.org/api/cameras/{nid}/image", "ca": "https://cwwp2.dot.ca.gov/data/d7/cctv/image/{nid}/{nid}.jpg",
        "bc": "https://images.drivebc.ca/bchighwaycam/pub/cameras/{nid}.jpg", "on": "https://511on.ca/map/Cctv/{nid}",
        "ab": "https://511.alberta.ca/map/Cctv/{nid}", "nz": "https://www.trafficnz.info/camera/{nid}.jpg", "de": "https://webcam.autobahn.de/mock/{nid}.jpg"}
_ROADS = ("Main St", "Ring Rd", "Hwy 1", "Harbour Rd", "Bridge Approach", "Tunnel Portal", "Central Ave", "Airport Link", "Expressway", "Port Gate")


def cctv_parsed(src, now=None):
    """Hasil pengurai NYATA atas contoh respons resmi sumber itu (dipakai juga sebagai bagian katalog tiruan)."""
    from terminal.providers import cctv as C
    if src == "tfl":
        return C.parse_tfl(tfl())
    if src == "sg":
        return C.parse_sg(sg(now))
    if src == "fi":
        return C.parse_fi(fi())
    if src == "hk":
        return C.parse_hk(hk())
    if src == "nyc":
        return C.parse_nyc(nyc())
    if src == "ca":
        return [c for d in range(1, 13) for c in C.parse_caltrans(caltrans(d))]
    if src == "bc":
        return C.parse_bc(bc())
    if src in ("on", "ab"):
        return C.parse_511(ibi511(src), src)
    if src == "nz":
        return C.parse_nz(nz())
    if src == "de":
        return C.parse_de(autobahn_cams("A3"), "A3")
    return []


def cctv_catalog(src, now=None):
    """Katalog tiruan rapat: hasil pengurai + kamera deterministik di wilayah nyata sumber (lewat cctv.cam -> daftar putih host)."""
    import random
    from terminal.providers import cctv as C
    out = cctv_parsed(src, now)
    n, areas = _CCTV_AREAS.get(src, (0, []))
    rnd = random.Random("cctv-" + src)
    for i in range(n):
        lat0, lon0, dl, dn = areas[i % len(areas)]
        lat, lon = lat0 + rnd.uniform(-dl, dl), lon0 + rnd.uniform(-dn, dn)
        nid = f"m{src}{i:03d}"
        x = C.cam(src, nid, f"{_ROADS[i % len(_ROADS)]} #{i + 1}", lat, lon, img=_IMG[src].format(nid=nid),
                  hls="https://wzmedia.dot.ca.gov/D7/mock.stream/playlist.m3u8" if src == "ca" and i % 5 == 0 else None)
        if x:
            out.append(x)
    return out


def osm_tile_items(ts, tw):
    """Tautan webcam OSM tiruan untuk satu ubin 2x2 derajat (domain dokumentasi example.org; Swiss = contoh Overpass)."""
    import random
    from terminal.providers import cctv as C
    s, w = ts * 2.0, tw * 2.0
    out = [x for x in C.parse_osm(overpass()) if s <= x["lat"] < s + 2 and w <= x["lon"] < w + 2]
    rnd = random.Random(f"osm-{ts}-{tw}")
    for k in range(rnd.choice((0, 1, 1, 2))):
        out.append(dict(id=f"osm:n{abs(ts) * 1000 + abs(tw) * 10 + k}", kind="link", src="osm", srcname="OpenStreetMap",
                        name=f"Webcam publik {ts},{tw}-{k}", lat=round(s + rnd.uniform(.2, 1.8), 5), lon=round(w + rnd.uniform(.2, 1.8), 5),
                        page=f"https://webcam.example.org/{ts}/{tw}/{k}", attrib="© OpenStreetMap contributors (ODbL)"))
    return out
