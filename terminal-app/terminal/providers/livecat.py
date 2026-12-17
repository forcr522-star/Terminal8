"""KATALOG LIVE (data statis): negara dunia, titik webcam publik, channel TV berita 24 jam, dan ZONA HOTSPOT pasar.

Dipakai oleh:
  - providers/livecam.py   : webcam publik per tempat (semua negara) -> dicari siaran live-nya di YouTube (tanpa API key)
  - providers/livetv.py    : katalog channel TV berita dunia (WORLD) di samping 12 channel inti LIVE NEWS TV
  - analytics/hotspots.py  : zona hotspot (Selat Hormuz, Laut Merah, Selat Taiwan, ...) -> webcam/TV mana yang relevan

Semua data di sini hanya fakta (nama, kota, koordinat perkiraan, handle/ID channel YouTube). ID siaran live TIDAK
disimpan permanen: siaran berganti ID saat dimulai ulang, jadi ID dicari ulang otomatis (lihat livecam / livetv).
"""
import re

REGIONS = [("AS", "Asia"), ("ME", "Timur Tengah"), ("EU", "Eropa"), ("AF", "Afrika"), ("AM", "Amerika"), ("OC", "Oseania")]
REGION_NAME = dict(REGIONS)

# ------------------------------------------------------------------------------------------------ negara (ISO2|nama|kota|lat|lon|region|ibu kota?)
# Kota = ibu kota, atau kota dengan webcam publik terbanyak bila ibu kota jarang punya (kolom terakhir 0).
_COUNTRIES = """
DZ|Algeria|Algiers|36.75|3.06|AF|1
AO|Angola|Luanda|-8.84|13.23|AF|1
BJ|Benin|Cotonou|6.37|2.39|AF|0
BW|Botswana|Gaborone|-24.65|25.91|AF|1
BF|Burkina Faso|Ouagadougou|12.37|-1.53|AF|1
BI|Burundi|Bujumbura|-3.38|29.36|AF|0
CV|Cape Verde|Praia|14.93|-23.51|AF|1
CM|Cameroon|Yaounde|3.85|11.5|AF|1
CF|Central African Republic|Bangui|4.39|18.56|AF|1
TD|Chad|N'Djamena|12.13|15.06|AF|1
KM|Comoros|Moroni|-11.7|43.26|AF|1
CG|Congo|Brazzaville|-4.27|15.27|AF|1
CD|DR Congo|Kinshasa|-4.32|15.31|AF|1
CI|Ivory Coast|Abidjan|5.36|-4.01|AF|0
DJ|Djibouti|Djibouti|11.59|43.15|AF|1
EG|Egypt|Cairo|30.04|31.24|AF|1
GQ|Equatorial Guinea|Malabo|3.75|8.78|AF|1
ER|Eritrea|Asmara|15.32|38.93|AF|1
SZ|Eswatini|Mbabane|-26.31|31.14|AF|1
ET|Ethiopia|Addis Ababa|9.03|38.74|AF|1
GA|Gabon|Libreville|0.39|9.45|AF|1
GM|Gambia|Banjul|13.45|-16.58|AF|1
GH|Ghana|Accra|5.6|-0.19|AF|1
GN|Guinea|Conakry|9.64|-13.58|AF|1
GW|Guinea-Bissau|Bissau|11.86|-15.6|AF|1
KE|Kenya|Nairobi|-1.29|36.82|AF|1
LS|Lesotho|Maseru|-29.31|27.48|AF|1
LR|Liberia|Monrovia|6.3|-10.8|AF|1
LY|Libya|Tripoli|32.89|13.19|AF|1
MG|Madagascar|Antananarivo|-18.88|47.51|AF|1
MW|Malawi|Lilongwe|-13.96|33.79|AF|1
ML|Mali|Bamako|12.64|-8.0|AF|1
MR|Mauritania|Nouakchott|18.09|-15.98|AF|1
MU|Mauritius|Port Louis|-20.16|57.5|AF|1
MA|Morocco|Casablanca|33.57|-7.59|AF|0
MZ|Mozambique|Maputo|-25.97|32.57|AF|1
NA|Namibia|Windhoek|-22.56|17.08|AF|1
NE|Niger|Niamey|13.51|2.11|AF|1
NG|Nigeria|Lagos|6.52|3.38|AF|0
RW|Rwanda|Kigali|-1.94|30.06|AF|1
ST|Sao Tome and Principe|Sao Tome|0.34|6.73|AF|1
SN|Senegal|Dakar|14.69|-17.45|AF|1
SC|Seychelles|Victoria|-4.62|55.45|AF|1
SL|Sierra Leone|Freetown|8.48|-13.23|AF|1
SO|Somalia|Mogadishu|2.05|45.32|AF|1
ZA|South Africa|Cape Town|-33.92|18.42|AF|0
SS|South Sudan|Juba|4.85|31.58|AF|1
SD|Sudan|Khartoum|15.5|32.56|AF|1
TZ|Tanzania|Dar es Salaam|-6.79|39.21|AF|0
TG|Togo|Lome|6.13|1.22|AF|1
TN|Tunisia|Tunis|36.81|10.18|AF|1
UG|Uganda|Kampala|0.35|32.58|AF|1
ZM|Zambia|Lusaka|-15.39|28.32|AF|1
ZW|Zimbabwe|Harare|-17.83|31.05|AF|1
AE|United Arab Emirates|Dubai|25.2|55.27|ME|0
BH|Bahrain|Manama|26.23|50.59|ME|1
IR|Iran|Tehran|35.69|51.39|ME|1
IQ|Iraq|Baghdad|33.31|44.37|ME|1
IL|Israel|Jerusalem|31.78|35.22|ME|1
JO|Jordan|Amman|31.95|35.93|ME|1
KW|Kuwait|Kuwait City|29.38|47.99|ME|1
LB|Lebanon|Beirut|33.89|35.5|ME|1
OM|Oman|Muscat|23.59|58.41|ME|1
PS|Palestine|Ramallah|31.9|35.2|ME|1
QA|Qatar|Doha|25.29|51.53|ME|1
SA|Saudi Arabia|Riyadh|24.71|46.68|ME|1
SY|Syria|Damascus|33.51|36.29|ME|1
TR|Turkey|Istanbul|41.01|28.98|ME|0
YE|Yemen|Sanaa|15.37|44.19|ME|1
AL|Albania|Tirana|41.33|19.82|EU|1
AD|Andorra|Andorra la Vella|42.51|1.52|EU|1
AM|Armenia|Yerevan|40.18|44.51|EU|1
AT|Austria|Vienna|48.21|16.37|EU|1
AZ|Azerbaijan|Baku|40.41|49.87|EU|1
BY|Belarus|Minsk|53.9|27.57|EU|1
BE|Belgium|Brussels|50.85|4.35|EU|1
BA|Bosnia and Herzegovina|Sarajevo|43.86|18.41|EU|1
BG|Bulgaria|Sofia|42.7|23.32|EU|1
HR|Croatia|Zagreb|45.81|15.98|EU|1
CY|Cyprus|Nicosia|35.17|33.36|EU|1
CZ|Czechia|Prague|50.08|14.44|EU|1
DK|Denmark|Copenhagen|55.68|12.57|EU|1
EE|Estonia|Tallinn|59.44|24.75|EU|1
FI|Finland|Helsinki|60.17|24.94|EU|1
FR|France|Paris|48.86|2.35|EU|1
GE|Georgia|Tbilisi|41.72|44.79|EU|1
DE|Germany|Berlin|52.52|13.4|EU|1
GI|Gibraltar|Gibraltar|36.14|-5.35|EU|1
GR|Greece|Athens|37.98|23.73|EU|1
HU|Hungary|Budapest|47.5|19.04|EU|1
IS|Iceland|Reykjavik|64.15|-21.94|EU|1
IE|Ireland|Dublin|53.35|-6.26|EU|1
IT|Italy|Rome|41.9|12.5|EU|1
XK|Kosovo|Pristina|42.66|21.17|EU|1
LV|Latvia|Riga|56.95|24.11|EU|1
LI|Liechtenstein|Vaduz|47.14|9.52|EU|1
LT|Lithuania|Vilnius|54.69|25.28|EU|1
LU|Luxembourg|Luxembourg|49.61|6.13|EU|1
MT|Malta|Valletta|35.9|14.51|EU|1
MD|Moldova|Chisinau|47.01|28.86|EU|1
MC|Monaco|Monaco|43.74|7.42|EU|1
ME|Montenegro|Podgorica|42.44|19.26|EU|1
NL|Netherlands|Amsterdam|52.37|4.9|EU|1
MK|North Macedonia|Skopje|41.99|21.43|EU|1
NO|Norway|Oslo|59.91|10.75|EU|1
PL|Poland|Warsaw|52.23|21.01|EU|1
PT|Portugal|Lisbon|38.72|-9.14|EU|1
RO|Romania|Bucharest|44.43|26.1|EU|1
RU|Russia|Moscow|55.76|37.62|EU|1
SM|San Marino|San Marino|43.94|12.45|EU|1
RS|Serbia|Belgrade|44.79|20.45|EU|1
SK|Slovakia|Bratislava|48.15|17.11|EU|1
SI|Slovenia|Ljubljana|46.06|14.51|EU|1
ES|Spain|Madrid|40.42|-3.7|EU|1
SE|Sweden|Stockholm|59.33|18.07|EU|1
CH|Switzerland|Zurich|47.37|8.54|EU|0
UA|Ukraine|Kyiv|50.45|30.52|EU|1
GB|United Kingdom|London|51.51|-0.13|EU|1
VA|Vatican City|Vatican|41.9|12.45|EU|1
AF|Afghanistan|Kabul|34.53|69.17|AS|1
BD|Bangladesh|Dhaka|23.81|90.41|AS|1
BT|Bhutan|Thimphu|27.47|89.64|AS|1
BN|Brunei|Bandar Seri Begawan|4.9|114.94|AS|1
KH|Cambodia|Phnom Penh|11.56|104.92|AS|1
CN|China|Beijing|39.9|116.41|AS|1
HK|Hong Kong|Hong Kong|22.29|114.17|AS|1
MO|Macau|Macau|22.2|113.54|AS|1
IN|India|New Delhi|28.61|77.21|AS|1
ID|Indonesia|Jakarta|-6.21|106.85|AS|1
JP|Japan|Tokyo|35.68|139.69|AS|1
KZ|Kazakhstan|Almaty|43.24|76.89|AS|0
KG|Kyrgyzstan|Bishkek|42.87|74.59|AS|1
LA|Laos|Vientiane|17.98|102.63|AS|1
MY|Malaysia|Kuala Lumpur|3.14|101.69|AS|1
MV|Maldives|Male|4.18|73.51|AS|1
MN|Mongolia|Ulaanbaatar|47.89|106.91|AS|1
MM|Myanmar|Yangon|16.87|96.2|AS|0
NP|Nepal|Kathmandu|27.72|85.32|AS|1
KP|North Korea|Pyongyang|39.04|125.76|AS|1
PK|Pakistan|Islamabad|33.68|73.05|AS|1
PH|Philippines|Manila|14.6|120.98|AS|1
SG|Singapore|Singapore|1.28|103.85|AS|1
KR|South Korea|Seoul|37.57|126.98|AS|1
LK|Sri Lanka|Colombo|6.93|79.86|AS|1
TW|Taiwan|Taipei|25.03|121.57|AS|1
TJ|Tajikistan|Dushanbe|38.56|68.79|AS|1
TH|Thailand|Bangkok|13.76|100.5|AS|1
TL|Timor-Leste|Dili|-8.56|125.57|AS|1
TM|Turkmenistan|Ashgabat|37.96|58.33|AS|1
UZ|Uzbekistan|Tashkent|41.3|69.24|AS|1
VN|Vietnam|Hanoi|21.03|105.85|AS|1
AG|Antigua and Barbuda|St. John's|17.12|-61.85|AM|1
AR|Argentina|Buenos Aires|-34.6|-58.38|AM|1
BS|Bahamas|Nassau|25.05|-77.35|AM|1
BB|Barbados|Bridgetown|13.1|-59.62|AM|1
BZ|Belize|Belize City|17.5|-88.2|AM|0
BO|Bolivia|La Paz|-16.5|-68.15|AM|1
BR|Brazil|Rio de Janeiro|-22.91|-43.17|AM|0
CA|Canada|Toronto|43.65|-79.38|AM|0
CL|Chile|Santiago|-33.45|-70.67|AM|1
CO|Colombia|Bogota|4.71|-74.07|AM|1
CR|Costa Rica|San Jose|9.93|-84.08|AM|1
CU|Cuba|Havana|23.11|-82.37|AM|1
DM|Dominica|Roseau|15.3|-61.39|AM|1
DO|Dominican Republic|Santo Domingo|18.49|-69.93|AM|1
EC|Ecuador|Quito|-0.18|-78.47|AM|1
SV|El Salvador|San Salvador|13.69|-89.22|AM|1
GD|Grenada|St. George's|12.06|-61.75|AM|1
GT|Guatemala|Guatemala City|14.63|-90.51|AM|1
GY|Guyana|Georgetown|6.8|-58.16|AM|1
HT|Haiti|Port-au-Prince|18.59|-72.31|AM|1
HN|Honduras|Tegucigalpa|14.07|-87.19|AM|1
JM|Jamaica|Kingston|17.97|-76.79|AM|1
MX|Mexico|Mexico City|19.43|-99.13|AM|1
NI|Nicaragua|Managua|12.11|-86.24|AM|1
PA|Panama|Panama City|8.98|-79.52|AM|1
PY|Paraguay|Asuncion|-25.26|-57.58|AM|1
PE|Peru|Lima|-12.05|-77.04|AM|1
PR|Puerto Rico|San Juan|18.47|-66.11|AM|1
KN|Saint Kitts and Nevis|Basseterre|17.3|-62.72|AM|1
LC|Saint Lucia|Castries|14.01|-60.99|AM|1
VC|Saint Vincent and the Grenadines|Kingstown|13.16|-61.22|AM|1
SR|Suriname|Paramaribo|5.85|-55.2|AM|1
TT|Trinidad and Tobago|Port of Spain|10.66|-61.51|AM|1
US|United States|New York|40.76|-73.99|AM|0
UY|Uruguay|Montevideo|-34.9|-56.16|AM|1
VE|Venezuela|Caracas|10.48|-66.9|AM|1
AU|Australia|Sydney|-33.86|151.21|OC|0
FJ|Fiji|Suva|-18.14|178.44|OC|1
KI|Kiribati|Tarawa|1.45|173.0|OC|1
MH|Marshall Islands|Majuro|7.09|171.38|OC|1
FM|Micronesia|Palikir|6.92|158.16|OC|1
NR|Nauru|Yaren|-0.55|166.92|OC|1
NZ|New Zealand|Auckland|-36.85|174.76|OC|0
PW|Palau|Ngerulmud|7.5|134.62|OC|1
PG|Papua New Guinea|Port Moresby|-9.44|147.18|OC|1
WS|Samoa|Apia|-13.83|-171.76|OC|1
SB|Solomon Islands|Honiara|-9.43|159.95|OC|1
TO|Tonga|Nuku'alofa|-21.14|-175.2|OC|1
TV|Tuvalu|Funafuti|-8.52|179.2|OC|1
VU|Vanuatu|Port Vila|-17.73|168.32|OC|1
"""

# ------------------------------------------------------------------------------------------------ titik webcam tambahan
# id|nama tampilan|ISO2|lat|lon|tag (koma)|kueri pencarian (kosong = "<nama> live cam")|ID video YouTube awal (koma, opsional)
# Tag: capital, finance, port, strait, energy, conflict, landmark, beach. Video awal = siaran 24 jam yang pernah tercatat;
# bila sudah tidak live, sistem otomatis memakai hasil pencarian siaran live terbaru di tempat itu.
_SPOTS = """
ae-abu-dhabi|Abu Dhabi|AE|24.47|54.37|capital,energy|Abu Dhabi live cam|
ae-dubai-marina|Dubai Marina|AE|25.08|55.14|finance|Dubai Marina live cam|
ae-fujairah|Fujairah · Teluk Oman|AE|25.12|56.33|port,strait,energy|Fujairah live cam|
sa-jeddah|Jeddah · Laut Merah|SA|21.54|39.17|port|Jeddah live cam|
sa-mecca|Makkah · Masjidil Haram|SA|21.42|39.83|landmark|Makkah live|eC4LfEVxvKg
sa-medina|Madinah|SA|24.47|39.61|landmark|Madinah live|naaOMgZbIHQ
il-tel-aviv|Tel Aviv|IL|32.08|34.78|finance,beach|Tel Aviv live cam|
il-haifa|Haifa · pelabuhan|IL|32.82|34.99|port|Haifa live cam|
il-eilat|Eilat · Laut Merah|IL|29.55|34.95|port|Eilat live cam|
jo-aqaba|Aqaba · Laut Merah|JO|29.53|35.0|port|Aqaba live cam|
eg-suez|Terusan Suez|EG|30.6|32.33|strait,port|Suez Canal live cam|
eg-port-said|Port Said|EG|31.26|32.3|port|Port Said live cam|
tr-ankara|Ankara|TR|39.93|32.86|capital|Ankara live cam|
tr-bosphorus|Selat Bosporus · Istanbul|TR|41.05|29.03|strait,port|Bosphorus live cam|bbVe5h7X3uw
iq-basra|Basra · terminal minyak|IQ|30.51|47.78|energy,port|Basra live|
ye-aden|Aden · Teluk Aden|YE|12.79|45.03|port,strait|Aden live|
ua-odesa|Odesa · Laut Hitam|UA|46.48|30.73|port,conflict|Odesa live cam|
ua-kharkiv|Kharkiv|UA|49.99|36.23|conflict|Kharkiv live cam|
ua-lviv|Lviv|UA|49.84|24.03||Lviv live cam|
ru-st-petersburg|St. Petersburg|RU|59.94|30.31|port|Saint Petersburg live cam|CjtIYbmVfck
de-frankfurt|Frankfurt · ECB|DE|50.11|8.68|finance|Frankfurt skyline live cam|
de-hamburg|Pelabuhan Hamburg|DE|53.54|9.97|port|Hamburg port live cam|
nl-rotterdam|Pelabuhan Rotterdam|NL|51.9|4.48|port,energy|Rotterdam port live cam|
be-antwerp|Pelabuhan Antwerp|BE|51.26|4.4|port|Antwerp port live cam|
ch-bern|Bern|CH|46.95|7.45|capital|Bern live cam|
fr-marseille|Marseille|FR|43.3|5.37|port|Marseille live cam|
it-milan|Milan · Borsa|IT|45.46|9.19|finance|Milan live cam|
it-venice|Venesia|IT|45.44|12.33|landmark|Venice live cam|
es-barcelona|Barcelona|ES|41.39|2.17|port|Barcelona live cam|
gr-piraeus|Piraeus · pelabuhan|GR|37.94|23.65|port|Piraeus live cam|
ge-batumi|Batumi · Laut Hitam|GE|41.64|41.63|port|Batumi live cam|
no-bergen|Bergen · Laut Utara|NO|60.39|5.32|port,energy|Bergen live cam|
pl-gdansk|Gdansk · Baltik|PL|54.35|18.65|port|Gdansk live cam|
gb-london-city|London · City & Canary Wharf|GB|51.505|-0.02|finance|London skyline live cam|zMCea32gpmg
cn-shanghai|Shanghai · The Bund|CN|31.24|121.49|finance,port|Shanghai live cam|Z-g8M1QGKbg
cn-shenzhen|Shenzhen|CN|22.54|114.06|finance|Shenzhen live cam|
tw-kaohsiung|Kaohsiung · pelabuhan|TW|22.62|120.3|port|Kaohsiung live cam|
tw-keelung|Keelung · pelabuhan|TW|25.13|121.74|port|Keelung live cam|
jp-osaka|Osaka|JP|34.69|135.5||Osaka live cam|
jp-yokohama|Yokohama · pelabuhan|JP|35.45|139.64|port|Yokohama live cam|
kr-busan|Busan · pelabuhan|KR|35.1|129.04|port|Busan live cam|
in-mumbai|Mumbai|IN|19.07|72.88|finance,port|Mumbai live cam|
pk-karachi|Karachi|PK|24.86|67.0|port|Karachi live cam|
id-surabaya|Surabaya|ID|-7.25|112.75|port|Surabaya live cam|
id-bali|Bali|ID|-8.65|115.22|beach|Bali live cam|
vn-ho-chi-minh|Ho Chi Minh City|VN|10.78|106.7|finance|Ho Chi Minh City live cam|
kz-astana|Astana|KZ|51.17|71.45|capital|Astana live cam|
us-washington|Washington DC|US|38.89|-77.01|capital|Washington DC live cam|oDCAAfOSqvA
us-wall-street|Wall Street · NYSE|US|40.71|-74.01|finance|Wall Street live cam|
us-times-square|Times Square|US|40.758|-73.985|landmark|Times Square live cam|JQ_jwk_7OVE,VGnFLdQW39A
us-chicago|Chicago · CME|US|41.88|-87.63|finance|Chicago live cam|
us-houston|Houston · energi|US|29.76|-95.37|energy,port|Houston live cam|
us-los-angeles|Los Angeles|US|34.05|-118.24||Los Angeles live cam|EO_1LWqsCNE
us-la-port|Pelabuhan LA / Long Beach|US|33.74|-118.27|port|Port of Los Angeles live cam|
us-miami|Miami|US|25.76|-80.19|beach|Miami live cam|WT69M210Z18,bi7B4EmyHHs,4fzzp0XVPoA
us-san-francisco|San Francisco|US|37.81|-122.42||San Francisco live cam|
ca-ottawa|Ottawa|CA|45.42|-75.7|capital|Ottawa live cam|
ca-vancouver|Vancouver · pelabuhan|CA|49.29|-123.11|port|Vancouver live cam|
pa-canal|Terusan Panama · Miraflores|PA|9.02|-79.59|strait,port|Panama Canal live cam|
br-sao-paulo|Sao Paulo · B3|BR|-23.55|-46.63|finance|Sao Paulo live cam|
br-santos|Pelabuhan Santos|BR|-23.96|-46.33|port|Santos port live cam|
br-brasilia|Brasilia|BR|-15.79|-47.88|capital|Brasilia live cam|
au-melbourne|Melbourne|AU|-37.81|144.96||Melbourne live cam|
au-canberra|Canberra|AU|-35.28|149.13|capital|Canberra live cam|
nz-wellington|Wellington|NZ|-41.29|174.78|capital|Wellington live cam|
za-johannesburg|Johannesburg · JSE|ZA|-26.2|28.05|finance|Johannesburg live cam|
ng-abuja|Abuja|NG|9.08|7.4|capital|Abuja live|
ma-rabat|Rabat|MA|34.02|-6.84|capital|Rabat live cam|
ma-tangier|Tangier · Selat Gibraltar|MA|35.77|-5.8|strait,port|Tangier live cam|
ke-mombasa|Mombasa · pelabuhan|KE|-4.04|39.67|port|Mombasa live cam|
us-new-orleans|New Orleans · Mississippi|US|29.95|-90.07|port|New Orleans live cam|
us-las-vegas|Las Vegas Strip|US|36.11|-115.17|landmark|Las Vegas Strip live cam|
us-seattle|Seattle|US|47.61|-122.33|port|Seattle live cam|
us-boston|Boston|US|42.36|-71.06|finance|Boston live cam|
us-atlanta|Atlanta|US|33.75|-84.39||Atlanta live cam|
us-denver|Denver|US|39.74|-104.99||Denver live cam|
us-dallas|Dallas|US|32.78|-96.8|energy|Dallas live cam|
us-phoenix|Phoenix|US|33.45|-112.07||Phoenix live cam|
us-philadelphia|Philadelphia|US|39.95|-75.17||Philadelphia live cam|
us-san-diego|San Diego · teluk|US|32.71|-117.17|port|San Diego bay live cam|
us-norfolk|Norfolk · Hampton Roads|US|36.95|-76.33|port|Norfolk Virginia live cam|
us-honolulu|Honolulu · Pearl Harbor|US|21.31|-157.86|port|Honolulu live cam|
us-anchorage|Anchorage|US|61.22|-149.9||Anchorage live cam|
us-key-west|Key West|US|24.56|-81.78|beach|Key West live cam|
us-niagara|Air Terjun Niagara|US|43.08|-79.07|landmark|Niagara Falls live cam|
us-nashville|Nashville|US|36.16|-86.78||Nashville live cam|
us-galveston|Galveston · Teluk Meksiko|US|29.3|-94.8|port,energy|Galveston live cam|
us-cape-canaveral|Cape Canaveral|US|28.39|-80.6|landmark|Cape Canaveral live cam|
us-yellowstone|Yellowstone|US|44.46|-110.83|landmark|Yellowstone live cam|
ca-montreal|Montreal|CA|45.5|-73.57||Montreal live cam|
ca-calgary|Calgary|CA|51.05|-114.07|energy|Calgary live cam|
ca-halifax|Halifax · pelabuhan|CA|44.65|-63.57|port|Halifax live cam|
ca-quebec|Quebec City|CA|46.81|-71.21|landmark|Quebec City live cam|
mx-cancun|Cancun|MX|21.16|-86.85|beach|Cancun live cam|
mx-veracruz|Veracruz · pelabuhan|MX|19.2|-96.13|port|Veracruz live cam|
mx-tijuana|Tijuana · perbatasan AS|MX|32.53|-117.02||Tijuana live cam|
mx-monterrey|Monterrey|MX|25.69|-100.32||Monterrey live cam|
mx-guadalajara|Guadalajara|MX|20.67|-103.35||Guadalajara live cam|
br-salvador|Salvador|BR|-12.97|-38.5||Salvador Bahia live cam|
br-florianopolis|Florianopolis|BR|-27.6|-48.55|beach|Florianopolis live cam|
br-foz|Foz do Iguacu|BR|-25.55|-54.59|landmark|Foz do Iguacu live cam|
br-paranagua|Paranagua · pelabuhan|BR|-25.5|-48.52|port|Paranagua port live cam|
ar-mar-del-plata|Mar del Plata|AR|-38.0|-57.55|beach|Mar del Plata live cam|
ar-ushuaia|Ushuaia|AR|-54.8|-68.3|port|Ushuaia live cam|
ar-cordoba|Cordoba|AR|-31.42|-64.18||Cordoba Argentina live cam|
ar-rosario|Rosario · pelabuhan biji-bijian|AR|-32.95|-60.64|port|Rosario live cam|
cl-valparaiso|Valparaiso · pelabuhan|CL|-33.05|-71.62|port|Valparaiso live cam|
cl-antofagasta|Antofagasta · tembaga|CL|-23.65|-70.4|port,energy|Antofagasta live cam|
pe-callao|Callao · pelabuhan|PE|-12.05|-77.15|port|Callao live cam|
pe-cusco|Cusco|PE|-13.53|-71.97|landmark|Cusco live cam|
co-cartagena|Cartagena|CO|10.39|-75.51|port|Cartagena live cam|
co-medellin|Medellin|CO|6.24|-75.58||Medellin live cam|
ve-maracaibo|Maracaibo · minyak|VE|10.65|-71.64|energy|Maracaibo live cam|
ec-guayaquil|Guayaquil|EC|-2.19|-79.89|port|Guayaquil live cam|
uy-punta-del-este|Punta del Este|UY|-34.96|-54.95|beach|Punta del Este live cam|
do-punta-cana|Punta Cana|DO|18.58|-68.4|beach|Punta Cana live cam|
gb-manchester|Manchester|GB|53.48|-2.24||Manchester live cam|
gb-edinburgh|Edinburgh|GB|55.95|-3.19|landmark|Edinburgh live cam|
gb-dover|Dover · Selat Inggris|GB|51.12|1.31|port,strait|Dover live cam|
gb-southampton|Southampton · pelabuhan|GB|50.9|-1.4|port|Southampton port live cam|
gb-liverpool|Liverpool|GB|53.41|-2.99|port|Liverpool live cam|
gb-aberdeen|Aberdeen · minyak Laut Utara|GB|57.15|-2.09|port,energy|Aberdeen harbour live cam|
gb-belfast|Belfast|GB|54.6|-5.93|port|Belfast live cam|
ie-cork|Cork|IE|51.9|-8.47|port|Cork live cam|
fr-nice|Nice · Cote d'Azur|FR|43.7|7.27|beach|Nice live cam|
fr-le-havre|Le Havre · pelabuhan|FR|49.49|0.11|port|Le Havre live cam|
fr-lyon|Lyon|FR|45.76|4.84||Lyon live cam|
fr-calais|Calais · Selat Inggris|FR|50.95|1.86|port,strait|Calais live cam|
fr-chamonix|Chamonix · Mont Blanc|FR|45.92|6.87|landmark|Chamonix live cam|
fr-bordeaux|Bordeaux|FR|44.84|-0.58||Bordeaux live cam|
de-munich|Munich|DE|48.14|11.58||Munich live cam|
de-cologne|Cologne|DE|50.94|6.96|landmark|Cologne cathedral live cam|
de-dusseldorf|Dusseldorf|DE|51.23|6.77|finance|Dusseldorf live cam|
de-zugspitze|Zugspitze|DE|47.42|10.99|landmark|Zugspitze live cam|
de-kiel|Terusan Kiel|DE|54.37|10.14|strait,port|Kiel Canal live cam|
de-bremerhaven|Bremerhaven · pelabuhan|DE|53.54|8.58|port|Bremerhaven live cam|
nl-scheveningen|Scheveningen · Den Haag|NL|52.11|4.27|beach|Scheveningen live cam|
be-ostend|Ostend|BE|51.23|2.92|beach|Ostend live cam|
ch-geneva|Jenewa|CH|46.2|6.15|finance|Geneva live cam|
ch-zermatt|Zermatt · Matterhorn|CH|46.02|7.75|landmark|Zermatt Matterhorn live cam|
at-salzburg|Salzburg|AT|47.8|13.04||Salzburg live cam|
it-naples|Naples · Vesuvius|IT|40.85|14.27|port|Naples Vesuvius live cam|
it-genoa|Genoa · pelabuhan|IT|44.41|8.93|port|Genoa port live cam|
it-trieste|Trieste · pipa minyak|IT|45.65|13.77|port,energy|Trieste live cam|
it-etna|Gunung Etna|IT|37.75|15.0|landmark|Etna live cam|
it-florence|Florence|IT|43.77|11.25|landmark|Florence live cam|
it-messina|Selat Messina|IT|38.19|15.56|strait|Messina strait live cam|
es-valencia|Valencia · pelabuhan|ES|39.45|-0.32|port|Valencia live cam|
es-algeciras|Algeciras · Gibraltar|ES|36.13|-5.44|port,strait|Algeciras live cam|
es-malaga|Malaga|ES|36.72|-4.42|beach|Malaga live cam|
es-tenerife|Tenerife|ES|28.29|-16.63|beach|Tenerife live cam|
es-mallorca|Mallorca|ES|39.57|2.65|beach|Palma de Mallorca live cam|
es-bilbao|Bilbao|ES|43.26|-2.93|port|Bilbao live cam|
pt-porto|Porto|PT|41.15|-8.61|port|Porto live cam|
pt-madeira|Madeira|PT|32.65|-16.91|beach|Madeira live cam|
gr-santorini|Santorini|GR|36.42|25.43|landmark|Santorini live cam|
gr-thessaloniki|Thessaloniki|GR|40.64|22.94|port|Thessaloniki live cam|
gr-corinth|Terusan Korintus|GR|37.93|22.99|strait|Corinth canal live cam|
tr-izmir|Izmir|TR|38.42|27.14|port|Izmir live cam|
tr-canakkale|Selat Dardanela · Canakkale|TR|40.15|26.41|strait|Canakkale live cam|
tr-antalya|Antalya|TR|36.89|30.7|beach|Antalya live cam|
tr-iskenderun|Iskenderun · Ceyhan|TR|36.59|36.17|port,energy|Iskenderun live cam|
no-tromso|Tromso|NO|69.65|18.96||Tromso live cam|
no-hammerfest|Hammerfest · LNG|NO|70.66|23.68|energy,port|Hammerfest live cam|
se-gothenburg|Gothenburg · pelabuhan|SE|57.71|11.97|port|Gothenburg live cam|
se-malmo|Malmo · Oresund|SE|55.6|13.0|strait|Malmo Oresund live cam|
dk-skagen|Skagen · Skagerrak|DK|57.72|10.58|strait|Skagen live cam|
dk-great-belt|Selat Great Belt|DK|55.34|11.03|strait|Great Belt bridge live cam|
fi-rovaniemi|Rovaniemi · Lapland|FI|66.5|25.73||Rovaniemi live cam|
is-reykjanes|Reykjanes · gunung api|IS|63.88|-22.43|landmark|Reykjanes volcano live cam|
lt-klaipeda|Klaipeda · LNG|LT|55.71|21.13|port,energy|Klaipeda live cam|
ee-narva|Narva · perbatasan Rusia|EE|59.38|28.19|conflict|Narva live cam|
pl-krakow|Krakow|PL|50.06|19.94|landmark|Krakow live cam|
pl-rzeszow|Rzeszow · jalur bantuan Ukraina|PL|50.04|22.0|conflict|Rzeszow live cam|
ro-constanta|Constanta · Laut Hitam|RO|44.17|28.65|port|Constanta live cam|
bg-varna|Varna · Laut Hitam|BG|43.2|27.92|port|Varna live cam|
hr-split|Split|HR|43.51|16.44|port|Split live cam|
hr-dubrovnik|Dubrovnik|HR|42.65|18.09|landmark|Dubrovnik live cam|
me-kotor|Kotor|ME|42.42|18.77|port|Kotor live cam|
cy-limassol|Limassol|CY|34.68|33.04|port|Limassol live cam|
ua-dnipro|Dnipro|UA|48.46|35.05|conflict|Dnipro live cam|
ua-zaporizhzhia|Zaporizhzhia|UA|47.84|35.14|conflict,energy|Zaporizhzhia live cam|
ru-novorossiysk|Novorossiysk · minyak|RU|44.72|37.77|port,energy|Novorossiysk live cam|
ru-vladivostok|Vladivostok|RU|43.12|131.89|port|Vladivostok live cam|
ru-murmansk|Murmansk|RU|68.97|33.08|port|Murmansk live cam|
ru-sochi|Sochi|RU|43.6|39.73|beach|Sochi live cam|
ru-kaliningrad|Kaliningrad|RU|54.71|20.51|conflict,port|Kaliningrad live cam|
kz-aktau|Aktau · Laut Kaspia|KZ|43.65|51.17|port,energy|Aktau live cam|
uz-samarkand|Samarkand|UZ|39.65|66.96|landmark|Samarkand live cam|
ir-bandar-abbas|Bandar Abbas · Selat Hormuz|IR|27.18|56.27|port,strait|Bandar Abbas live|
ir-kish|Pulau Kish|IR|26.53|53.98|beach|Kish island live|
ir-isfahan|Isfahan|IR|32.65|51.67|landmark|Isfahan live|
om-khasab|Khasab · Selat Hormuz|OM|26.18|56.25|strait|Khasab live cam|
om-salalah|Salalah · pelabuhan|OM|17.02|54.09|port|Salalah live cam|
ae-jebel-ali|Jebel Ali · pelabuhan|AE|25.01|55.06|port|Jebel Ali live cam|
sa-dammam|Dammam · Teluk Persia|SA|26.43|50.1|port,energy|Dammam live cam|
sa-yanbu|Yanbu · Laut Merah|SA|24.09|38.06|port,energy|Yanbu live cam|
il-ashkelon|Ashkelon · dekat Gaza|IL|31.67|34.57|conflict|Ashkelon live cam|
il-golan|Dataran Tinggi Golan|IL|33.0|35.75|conflict|Golan Heights live cam|
il-metula|Metula · perbatasan Lebanon|IL|33.28|35.58|conflict|Metula live cam|
iq-erbil|Erbil|IQ|36.19|44.01||Erbil live cam|
eg-sharm|Sharm el-Sheikh · Laut Merah|EG|27.91|34.33|beach|Sharm el Sheikh live cam|
eg-alexandria|Alexandria|EG|31.2|29.92|port|Alexandria live cam|
eg-giza|Piramida Giza|EG|29.98|31.13|landmark|Giza pyramids live cam|
eg-ismailia|Ismailia · Terusan Suez|EG|30.6|32.27|strait|Ismailia live cam|
ye-hodeidah|Hodeidah · Laut Merah|YE|14.8|42.95|port,conflict|Hodeidah live|
za-durban|Durban · pelabuhan|ZA|-29.86|31.03|port|Durban live cam|
za-kruger|Kruger · safari|ZA|-24.0|31.5|landmark|Kruger safari live cam|
ke-masai-mara|Masai Mara|KE|-1.5|35.14|landmark|Masai Mara live cam|
tz-zanzibar|Zanzibar|TZ|-6.16|39.19|beach|Zanzibar live cam|
ma-marrakech|Marrakech|MA|31.63|-8.0|landmark|Marrakech live cam|
gh-tema|Tema · pelabuhan|GH|5.64|0.01|port|Tema port live cam|
na-walvis|Walvis Bay|NA|-22.96|14.5|port|Walvis Bay live cam|
cn-guangzhou|Guangzhou|CN|23.13|113.26|port|Guangzhou live cam|
cn-qingdao|Qingdao · pelabuhan|CN|36.07|120.38|port|Qingdao live cam|
cn-xiamen|Xiamen · Selat Taiwan|CN|24.48|118.09|port,strait|Xiamen live cam|
cn-chongqing|Chongqing|CN|29.56|106.55||Chongqing live cam|
cn-ningbo|Ningbo-Zhoushan · pelabuhan|CN|29.87|121.55|port|Ningbo live cam|
cn-tianjin|Tianjin · pelabuhan|CN|39.08|117.2|port|Tianjin live cam|
cn-sanya|Sanya · Hainan|CN|18.25|109.51|beach|Sanya live cam|
hk-victoria-harbour|Victoria Harbour|HK|22.29|114.17|port,finance|Victoria Harbour live cam|
tw-kinmen|Kinmen · Selat Taiwan|TW|24.44|118.32|strait,conflict|Kinmen live cam|
tw-taichung|Taichung|TW|24.15|120.67|port|Taichung live cam|
tw-hsinchu|Hsinchu · semikonduktor|TW|24.8|120.97|finance|Hsinchu live cam|
jp-shibuya|Shibuya Crossing|JP|35.66|139.7|landmark|Shibuya crossing live cam|
jp-kyoto|Kyoto|JP|35.01|135.77|landmark|Kyoto live cam|
jp-fuji|Gunung Fuji|JP|35.36|138.73|landmark|Mount Fuji live cam|
jp-sapporo|Sapporo|JP|43.06|141.35||Sapporo live cam|
jp-fukuoka|Fukuoka|JP|33.59|130.4|port|Fukuoka live cam|
jp-okinawa|Okinawa · Naha|JP|26.21|127.68|port|Okinawa live cam|
jp-hiroshima|Hiroshima|JP|34.39|132.46|landmark|Hiroshima live cam|
jp-nagoya|Nagoya · pelabuhan|JP|35.18|136.91|port|Nagoya live cam|
jp-sakurajima|Sakurajima · gunung api|JP|31.58|130.66|landmark|Sakurajima live cam|
kr-incheon|Incheon · pelabuhan|KR|37.46|126.7|port|Incheon live cam|
kr-paju|Paju · DMZ|KR|37.76|126.78|conflict|Paju DMZ live cam|
kr-ulsan|Ulsan · industri|KR|35.54|129.31|port,energy|Ulsan live cam|
kr-jeju|Jeju|KR|33.5|126.53|beach|Jeju live cam|
in-chennai|Chennai · pelabuhan|IN|13.08|80.27|port|Chennai live cam|
in-kolkata|Kolkata|IN|22.57|88.36|port|Kolkata live cam|
in-bengaluru|Bengaluru|IN|12.97|77.59|finance|Bengaluru live cam|
in-varanasi|Varanasi · Gangga|IN|25.32|83.01|landmark|Varanasi live|
in-goa|Goa|IN|15.5|73.83|beach|Goa live cam|
in-kandla|Kandla · minyak|IN|23.03|70.22|port,energy|Kandla port live|
in-amritsar|Amritsar|IN|31.62|74.88|landmark|Amritsar Golden Temple live|
in-srinagar|Srinagar · Kashmir|IN|34.08|74.8|conflict|Srinagar live cam|
pk-lahore|Lahore|PK|31.55|74.34||Lahore live|
pk-gwadar|Gwadar · pelabuhan|PK|25.13|62.32|port|Gwadar live|
bd-chittagong|Chittagong · pelabuhan|BD|22.33|91.83|port|Chittagong live|
np-everest|Everest|NP|27.99|86.93|landmark|Everest live cam|
id-bandung|Bandung|ID|-6.91|107.61||CCTV Bandung live|
id-yogyakarta|Yogyakarta · Malioboro|ID|-7.79|110.37|landmark|CCTV Jogja live|
id-semarang|Semarang|ID|-6.97|110.42|port|CCTV Semarang live|
id-solo|Solo|ID|-7.57|110.82||CCTV Solo live|
id-malang|Malang|ID|-7.98|112.63||CCTV Malang live|
id-bogor|Bogor|ID|-6.6|106.8||CCTV Bogor live|
id-puncak|Puncak · Bogor|ID|-6.7|106.98||CCTV Puncak Bogor live|
id-medan|Medan|ID|3.6|98.67||CCTV Medan live|
id-palembang|Palembang|ID|-2.99|104.76||CCTV Palembang live|
id-makassar|Makassar|ID|-5.15|119.43|port|CCTV Makassar live|
id-balikpapan|Balikpapan · energi|ID|-1.27|116.83|energy,port|CCTV Balikpapan live|
id-batam|Batam · Selat Malaka|ID|1.13|104.05|strait,port|Batam live cam|
id-tanjung-priok|Tanjung Priok · pelabuhan|ID|-6.1|106.88|port|Tanjung Priok live|
id-bromo|Gunung Bromo|ID|-7.94|112.95|landmark|Bromo live cam|
id-lombok|Lombok|ID|-8.65|116.32|beach|Lombok live cam|
my-penang|Penang|MY|5.41|100.33|port|Penang live cam|
my-johor|Johor Bahru|MY|1.46|103.76|strait|Johor Bahru live cam|
my-port-klang|Port Klang|MY|3.0|101.39|port|Port Klang live|
my-melaka|Melaka · Selat Malaka|MY|2.19|102.25|strait|Melaka live cam|
sg-marina-bay|Marina Bay|SG|1.28|103.86|finance|Marina Bay live cam|
sg-straits|Selat Singapura|SG|1.24|103.84|strait,port|Singapore strait ships live|
th-pattaya|Pattaya|TH|12.93|100.88|beach|Pattaya live cam|
th-phuket|Phuket|TH|7.88|98.39|beach|Phuket live cam|
th-chiang-mai|Chiang Mai|TH|18.79|98.98||Chiang Mai live cam|
th-laem-chabang|Laem Chabang · pelabuhan|TH|13.08|100.88|port|Laem Chabang live|
vn-da-nang|Da Nang|VN|16.05|108.22|beach|Da Nang live cam|
vn-hai-phong|Hai Phong · pelabuhan|VN|20.86|106.68|port|Hai Phong live|
vn-ha-long|Teluk Ha Long|VN|20.91|107.18|landmark|Ha Long bay live cam|
ph-cebu|Cebu|PH|10.32|123.89|port|Cebu live cam|
ph-subic|Teluk Subic|PH|14.82|120.28|port|Subic bay live cam|
ph-boracay|Boracay|PH|11.97|121.92|beach|Boracay live cam|
ph-davao|Davao|PH|7.07|125.61||Davao live cam|
kh-siem-reap|Siem Reap · Angkor|KH|13.36|103.86|landmark|Angkor Wat live cam|
au-brisbane|Brisbane|AU|-27.47|153.03||Brisbane live cam|
au-perth|Perth|AU|-31.95|115.86||Perth live cam|
au-gold-coast|Gold Coast|AU|-28.0|153.43|beach|Gold Coast live cam|
au-darwin|Darwin|AU|-12.46|130.84|port|Darwin live cam|
au-port-hedland|Port Hedland · bijih besi|AU|-20.31|118.58|port,energy|Port Hedland live|
au-newcastle|Newcastle · batu bara|AU|-32.93|151.78|port,energy|Newcastle harbour live cam|
au-adelaide|Adelaide|AU|-34.93|138.6||Adelaide live cam|
au-hobart|Hobart|AU|-42.88|147.33|port|Hobart live cam|
nz-queenstown|Queenstown|NZ|-45.03|168.66|landmark|Queenstown live cam|
nz-christchurch|Christchurch|NZ|-43.53|172.64||Christchurch live cam|
"""

# video 24 jam yang pernah tercatat untuk kota-kota katalog negara (dipakai sebagai kandidat pertama)
_CITY_VIDS = {"il-jerusalem": "zp6LNSoq000", "ua-kyiv": "e2gC37ILQmk", "fr-paris": "-xzg3wujOVM", "jp-tokyo": "_k-5U7IeK8g",
              "kr-seoul": "vk5BHoDxXf0", "tw-taipei": "z_fY1pj1VBw", "au-sydney": "5uZa3-RMFos"}


def slug(s):
    s = re.sub(r"[^a-z0-9]+", "-", (s or "").lower().replace("'", "")).strip("-")
    return s or "x"


def _countries():
    out = []
    for line in _COUNTRIES.strip().splitlines():
        cc, name, city, lat, lon, reg, cap = line.split("|")
        out.append(dict(cc=cc, name=name, city=city, lat=float(lat), lon=float(lon), region=reg, capital=cap == "1"))
    return out


COUNTRIES = _countries()
COUNTRY = {c["cc"]: c for c in COUNTRIES}


def _spots():
    out = []
    for c in COUNTRIES:                                       # 1 titik per negara: ibu kota / kota utama
        sid = f"{c['cc'].lower()}-{slug(c['city'])}"
        vids = [_CITY_VIDS[sid]] if sid in _CITY_VIDS else []
        out.append(dict(id=sid, name=c["city"], cc=c["cc"], country=c["name"], region=c["region"], lat=c["lat"], lon=c["lon"],
                        tags=["capital"] if c["capital"] else ["city"], q=f"{c['city']} {c['name']} live cam", vids=vids))
    for line in _SPOTS.strip().splitlines():
        sid, name, cc, lat, lon, tags, q, vids = line.split("|")
        c = COUNTRY[cc]
        out.append(dict(id=sid, name=name, cc=cc, country=c["name"], region=c["region"], lat=float(lat), lon=float(lon),
                        tags=[t for t in tags.split(",") if t], q=q or f"{name} live cam", vids=[v for v in vids.split(",") if v]))
    return out


SPOTS = _spots()
SPOT = {s["id"]: s for s in SPOTS}

# ------------------------------------------------------------------------------------------------ channel TV berita dunia
# id|nama|ISO2|bahasa|handle YouTube|ID channel (UC.., opsional)|flag (i = internasional, b = bisnis/pasar, 24 = siaran 24 jam)|keterangan
# 12 channel inti LIVE NEWS TV (Bloomberg, CNBC, ...) ada di providers/livetv.py (CHANNELS) dan TIDAK diulang di sini.
_TV = """
euronews|Euronews|FR|en|euronews||i,24|Euronews English: berita Eropa & dunia 24 jam
trtworld|TRT World|TR|en|TRTWorld||i,24|TRT World: berita dunia 24 jam dari Istanbul
cgtn|CGTN|CN|en|CGTNOfficial||i,24|CGTN: kanal berita internasional China
cna|CNA|SG|en|channelnewsasia||i,24,b|CNA: berita Asia & bisnis 24 jam (Singapura)
nhkworld|NHK World-Japan|JP|en|NHKWORLDJAPAN|UCSPEjw8F2nQDtmUKPFNF7_A|i,24|NHK World: berita Jepang & Asia
wion|WION|IN|en|WION||i,24|WION: berita dunia dari India
arirang|Arirang News|KR|en|ArirangCoKrArirangNEWS||i|Arirang: berita Korea Selatan (Inggris)
africanews|Africanews|CG|en|africanews|UC1_E8NeF5QHY2dtdLRBCCLA|i,24|Africanews: berita Afrika 24 jam
i24en|i24NEWS English|IL|en|i24NEWS_EN||i,24|i24NEWS: Israel & Timur Tengah 24 jam
iranintl|Iran International|IR|fa|IranIntl||24|Iran International: berita Iran 24 jam (Persia)
currenttime|Current Time TV|RU|ru|currenttimetv||24|Current Time (RFE/RL): Rusia & Ukraina 24 jam
f24es|France 24 Español|FR|es|France24_es||i,24|FRANCE 24 bahasa Spanyol
f24ar|France 24 Arabic|FR|ar|France24_ar||i,24|FRANCE 24 bahasa Arab
f24fr|France 24 Français|FR|fr|France24_fr||24|FRANCE 24 bahasa Prancis
dwes|DW Español|DE|es|dwespanol||i|DW bahasa Spanyol
dwar|DW Arabic|DE|ar|dwarabic||i|DW bahasa Arab
bbcarabic|BBC News Arabic|GB|ar|BBCArabic||i|BBC bahasa Arab
bbcpersian|BBC News Persian|GB|fa|BBCPersian||i|BBC bahasa Persia
cgtnar|CGTN Arabic|CN|ar||UCQmJk0ErE_FiorcLBsDKORA|i|CGTN bahasa Arab
cgtnes|CGTN Español|CN|es||UCd94YCD7yp6d-YZSRYWyeFA|i|CGTN bahasa Spanyol
cnnee|CNN en Español|US|es|cnnee||24|CNN en Español: Amerika Latin 24 jam
cnn|CNN|US|en|CNN||24|CNN: berita AS & dunia
foxnews|Fox News|US|en|FoxNews|||Fox News (liputan langsung)
foxbiz|Fox Business|US|en|FoxBusiness||b|Fox Business: pasar & ekonomi AS
abcnews|ABC News|US|en|ABCNews|UCBi2mrWuNuyYy4gbM6fU18Q|24|ABC News Live
cbsnews|CBS News|US|en|CBSNews||24|CBS News 24/7
nbcnews|NBC News|US|en|NBCNews|UCeY0bbntWzzVIaj2z3QigXg|24|NBC News NOW
livenow|LiveNOW from FOX|US|en|LiveNOWFOX||24|LiveNOW: liputan langsung tanpa jeda
newsmax|Newsmax|US|en|NewsmaxTV|||Newsmax
cspan|C-SPAN|US|en|cspan|||C-SPAN: Kongres & Gedung Putih langsung
pbs|PBS NewsHour|US|en|PBSNewsHour|||PBS NewsHour: acara penting langsung
scripps|Scripps News|US|en|ScrippsNews||24|Scripps News 24 jam
schwab|Schwab Network|US|en|SchwabNetwork||b|Schwab Network: pasar saham AS langsung (jam bursa)
kitco|Kitco News|CA|en|kitco||b|Kitco: emas & logam mulia
univision|Noticias Univision|US|es|UnivisionNoticias|||Univision
cbc|CBC News|CA|en|CBCNews|UCuFFtHWoLl5fauMMD5Ww2jA|24|CBC News Network
ctv|CTV News|CA|en|CTVNews|||CTV News
globalnews|Global News|CA|en|globalnews|||Global News Kanada
bnn|BNN Bloomberg|CA|en|BNNBloomberg||b|BNN Bloomberg: bisnis & pasar Kanada
milenio|Milenio|MX|es|MILENIO||24|Milenio Noticias
nmas|N+|MX|es|nmas|||N+ Noticias Meksiko
elfinanciero|El Financiero|MX|es|ElFinanciero_Mx||b|El Financiero Bloomberg: bisnis Meksiko
cnnbrasil|CNN Brasil|BR|pt|CNNbrasil|UCvdwhh_fDyWccR42-rReZLw|24|CNN Brasil
jovempan|Jovem Pan News|BR|pt|jovempannews||24|Jovem Pan News
recordnews|Record News|BR|pt|RecordNews|UCuiLR4p6wQ3xLEm15pEn1Xw|24|Record News
band|Band Jornalismo|BR|pt|BandJornalismo|||BandNews
infomoney|InfoMoney|BR|pt|InfoMoney||b|InfoMoney: pasar saham Brasil (B3)
tn|TN Todo Noticias|AR|es|todonoticias||24|TN Argentina
c5n|C5N|AR|es|c5n|UCFgk2Q2mVO1BklRQhSv6p0w|24|C5N Argentina
a24|A24|AR|es|A24com||24|A24 Argentina
lnmas|LN+|AR|es|LNmas||24|La Nación+
caracol|Noticias Caracol|CO|es|NoticiasCaracol|UC2Xq2PK-got3Rtz9ZJ32hLQ|24|Noticias Caracol
ntn24|NTN24|CO|es|NTN24|UCEJs1fTF3KszRJGxJY14VrA|i,24|NTN24: Amerika Latin & Venezuela 24 jam
t13|T13 Chile|CL|es||UCsRnhjcUCR78Q3Ud6OXCTNg|24|T13 en vivo
24horas|24 Horas TVN|CL|es|24HorasTVN||24|24 Horas Chile
rpp|RPP Noticias|PE|es|RPPNoticias|||RPP Peru
bbcnews|BBC News|GB|en|BBCNews|||BBC News (acara penting langsung)
gbnews|GB News|GB|en|GBNewsOnline||24|GB News
c4news|Channel 4 News|GB|en|Channel4News|||Channel 4 News
timesradio|Times Radio|GB|en|TimesRadio||24|Times Radio: politik & ekonomi Inggris
welt|WELT|DE|de|WELTVideoTV|UCZMsvbAhhRblVGXmEXW8TSA|24|WELT Nachrichtensender
ntvde|n-tv|DE|de|ntvde||24|n-tv Nachrichten
tagesschau|tagesschau|DE|de|tagesschau|||tagesschau (ARD)
phoenix|phoenix|DE|de|phoenix|||phoenix: parlemen & politik Jerman
franceinfo|franceinfo|FR|fr|franceinfo|UCO6K_kkdP-lnSCiO3tPx7WA|24|franceinfo 24 jam
bfmtv|BFMTV|FR|fr|BFMTV|UCXwDLMDV86ldKoFVc_g8P0g|24|BFMTV 24 jam
bfmbiz|BFM Business|FR|fr|BFMBusiness||b|BFM Business: ekonomi & pasar Prancis
lci|LCI|FR|fr|LCI||24|LCI 24 jam
tv5info|TV5MONDE Info|FR|fr|TV5MONDEInfo||i|TV5MONDE Info
euronewsfr|Euronews Français|FR|fr|euronewsfr||24|Euronews bahasa Prancis
rtve24|RTVE 24h|ES|es|RTVENoticias||24|Canal 24 Horas RTVE
euronewses|Euronews Español|ES|es|euronewses||24|Euronews bahasa Spanyol
skytg24|Sky TG24|IT|it|skytg24||24|Sky TG24
rainews|RaiNews24|IT|it|RaiNews||24|RaiNews24
cnnpt|CNN Portugal|PT|pt|CNNPortugal||24|CNN Portugal
sicnot|SIC Notícias|PT|pt|SICNoticias||24|SIC Notícias
nos|NOS|NL|nl|NOS|||NOS Journaal Belanda
tvpinfo|TVP Info|PL|pl|tvpinfo||24|TVP Info
republika|Telewizja Republika|PL|pl|Telewizja_Republika||24|Telewizja Republika
tvn24|TVN24|PL|pl|tvn24|||TVN24
uatv|UATV English|UA|en|UATV||i|UATV: berita Ukraina (Inggris)
espreso|Espreso TV|UA|uk|espresotv||24|Espreso TV Ukraina
tvrain|TV Rain|RU|ru|tvrain||24|TV Rain (Dozhd): berita Rusia independen
trthaber|TRT Haber|TR|tr|trthaber|UCBgTP2LOFVPmq15W-RH-WXA|24|TRT Haber
ntvtr|NTV Türkiye|TR|tr|NTV||24|NTV Turki
cnnturk|CNN TÜRK|TR|tr|cnnturk|UCV6zcRug6Hqp1UX_FdyUeBg|24|CNN Türk
haberturk|Habertürk|TR|tr|Haberturk||24|Habertürk
skai|SKAI|GR|el|skaigr|||SKAI Yunani
ert|ERT News|GR|el|ertgr|||ERT News Yunani
euronewsgr|Euronews Ελληνικά|GR|el||UC8HJZNfDPoySgW9DN3YGNaA|24|Euronews bahasa Yunani
rte|RTÉ News|IE|en|RTENews|||RTÉ News Irlandia
nrk|NRK|NO|no|nrk|||NRK Norwegia
ajarabic|Al Jazeera Arabic|QA|ar|AljazeeraChannel||24|Al Jazeera bahasa Arab 24 jam
ajmubasher|Al Jazeera Mubasher|QA|ar|ajmubasher||24|Al Jazeera Mubasher: siaran langsung
skynewsarabia|Sky News Arabia|AE|ar|skynewsarabia||24|Sky News Arabia 24 jam
alarabiya|Al Arabiya|AE|ar|AlArabiya||24|Al Arabiya 24 jam
alhadath|Al Hadath|AE|ar|AlHadath||24|Al Hadath 24 jam
asharq|Asharq News|SA|ar|asharqnews||24|Asharq News 24 jam
asharqbiz|Asharq Business|SA|ar|AsharqBusiness||b|Asharq Business: pasar Teluk & minyak
i24he|i24NEWS Ibrani|IL|he|i24NEWS_HE||24|i24NEWS bahasa Ibrani
kan11|Kan 11|IL|he|KAN11NEWS|||Kan 11 Israel
alqahera|Al Qahera News|EG|ar||UCktyejXTxWaKfrgp1Oq7CMQ|24|Al Qahera News 24 jam
rudaw|Rudaw|IQ|ku||UCAUHoE2Ykw0sguyi5AjhrjQ|24|Rudaw: Kurdistan Irak
tbs|TBS NEWS DIG|JP|ja|tbsnewsdig||24|TBS NEWS DIG 24 jam
ann|ANN News|JP|ja|ANNnewsCH||24|ANN News (TV Asahi)
ntvjp|NTV News Japan|JP|ja|ntv_news||24|日テレNEWS 24 jam
weathernews|Weathernews|JP|ja|weathernews||24|Weathernews: 24 jam, peringatan gempa & cuaca Jepang
ytn|YTN|KR|ko|ytnnews24||24|YTN 24 jam
yonhap|Yonhap News TV|KR|ko|yonhapnewstv||24|Yonhap News TV 24 jam
kbs|KBS News|KR|ko|newskbs|||KBS News
taiwanplus|TaiwanPlus News|TW|en|TaiwanPlusNews||i|TaiwanPlus: berita Taiwan (Inggris)
tvbs|TVBS News|TW|zh|TVBSNEWS01||24|TVBS 24 jam
setnews|SET News|TW|zh|setnews||24|SET 三立新聞 24 jam
ebc|EBC News|TW|zh|newsebc||24|EBC 東森新聞 24 jam
awani|Astro AWANI|MY|ms|astroawani||24|Astro AWANI 24 jam
kompastv|KompasTV|ID|id|KompasTV||24|Kompas TV: berita Indonesia 24 jam
metrotv|Metro TV|ID|id|metrotvnews||24|Metro TV
tvone|tvOne|ID|id|tvOneNews||24|tvOne
cnnid|CNN Indonesia|ID|id|CNNindonesiaOfficial||24|CNN Indonesia
idx|IDX Channel|ID|id|IDXChannel||b|IDX Channel: pasar modal Indonesia (BEI)
thaipbs|Thai PBS|TH|th|ThaiPBS|||Thai PBS
abscbn|ABS-CBN News|PH|en|ABSCBNNews|||ABS-CBN News
gma|GMA Integrated News|PH|fil|gmanews|||GMA News
ndtv|NDTV|IN|en|NDTV||24|NDTV 24x7
indiatoday|India Today|IN|en|indiatoday||24|India Today 24 jam
abp|ABP News|IN|hi||UCRWFSbif-RFENbBrSiez1DA|24|ABP News 24 jam
etnow|ET NOW|IN|en|ETNOW||b|ET NOW: pasar saham India
zeebiz|Zee Business|IN|hi|ZeeBusiness||b|Zee Business: pasar India
cnbcawaaz|CNBC Awaaz|IN|hi|CNBCAwaaz||b|CNBC Awaaz: pasar India (Hindi)
aajtak|Aaj Tak|IN|hi|aajtak||24|Aaj Tak 24 jam
republic|Republic World|IN|en|RepublicWorld||24|Republic World
ddnews|DD News|IN|hi|DDNewsLive||24|DD News
geonews|Geo News|PK|ur|geonews||24|Geo News 24 jam
ary|ARY News|PK|ur|ARYNEWSofficial||24|ARY News 24 jam
jamuna|Jamuna TV|BD|bn|JamunaTVbd||24|Jamuna TV Bangladesh
abcau|ABC News Australia|AU|en|abcnewsaustralia||24|ABC News Australia 24 jam
skyau|Sky News Australia|AU|en|SkyNewsAustralia||24|Sky News Australia
channelstv|Channels Television|NG|en|ChannelsTelevision|UCEXGDNclvmg6RW0vipJYsTQ|24|Channels TV Nigeria
arise|Arise News|NG|en|AriseNewsChannel|UCyEJX-kSj0kOOCS7Qlq2G7g|24|Arise News
ktn|KTN News|KE|en|ktnnews_kenya|UCKVsdeoHExltrWMuK0hOWmg|24|KTN News Kenya
citizen|Citizen TV Kenya|KE|en|citizentvkenya|||Citizen TV Kenya
ntvke|NTV Kenya|KE|en|ntvkenya|||NTV Kenya
enca|eNCA|ZA|en|encanews||24|eNCA Afrika Selatan
sabc|SABC News|ZA|en|SABCDigitalNews||24|SABC News
newzroom|Newzroom Afrika|ZA|en|NewzroomAfrika||24|Newzroom Afrika
joynews|JoyNews|GH|en|JoyNewsOnTV|||JoyNews Ghana
"""

# negara asal 12 channel inti (providers/livetv.CHANNELS) untuk penyaringan per negara/region di katalog dunia
CORE_CC = {"bloomberg": ("US", "i,24,b"), "yahoo": ("US", "b"), "cnbc": ("US", "b"), "cnbcid": ("ID", "b"), "reuters": ("GB", "i"),
           "cnbctv18": ("IN", "24,b"), "sky": ("GB", "i,24"), "dw": ("DE", "i,24"), "aljazeera": ("QA", "i,24"), "france24": ("FR", "i,24"),
           "wsj": ("US", "b"), "ft": ("GB", "b")}


def _tv():
    out = []
    for line in _TV.strip().splitlines():
        tid, name, cc, lang, handle, cid, flags, desc = line.split("|")
        c = COUNTRY[cc]
        out.append(dict(id=tid, name=name, cc=cc, country=c["name"], region=c["region"], lang=lang, handle=handle, cid=cid,
                        flags=[f for f in flags.split(",") if f], desc=desc))
    return out


WORLD_TV = _tv()

# ------------------------------------------------------------------------------------------------ ZONA HOTSPOT PASAR
# Zona = wilayah yang beritanya bisa mengguncang pasar. Skor dihitung dari data (analytics/hotspots.py); di sini hanya
# definisi: kata kunci berita, tempat (kunci geo.PLACES), negara (nama risk map), choke point (universe.CHOKEPOINTS),
# aset yang biasanya bereaksi, webcam (id SPOTS) dan TV (id channel) yang relevan, serta bobot strategis (tie-break).
ZONES = [
    dict(id="hormuz", name="Selat Hormuz & Teluk", lat=26.57, lon=56.25, radius=650, prior=3.0, choke="hormuz",
         kw=["hormuz", "persian gulf", "gulf of oman", "bandar abbas", "fujairah", "tanker seized", "irgc navy", "kharg"],
         places=["iran", "tehran", "uae", "oman", "qatar", "kuwait"], countries=["Iran", "Oman", "United Arab Emirates", "Qatar", "Kuwait", "Bahrain"],
         assets=["Brent Oil", "Crude Oil WTI", "Gold", "USDJPY", "USDCAD"],
         cams=["ae-fujairah", "ae-dubai-marina", "om-muscat", "qa-doha", "ae-dubai", "bh-manama", "ae-abu-dhabi", "kw-kuwait-city"],
         tv=["aljazeera", "iranintl", "skynewsarabia", "alarabiya", "alhadath"]),
    dict(id="iran", name="Iran", lat=32.4, lon=53.7, radius=900, prior=2.5, choke=None,
         kw=["iran", "iranian", "tehran", "irgc", "khamenei", "isfahan", "natanz", "fordow", "pezeshkian"],
         places=["iran", "tehran"], countries=["Iran"], assets=["Brent Oil", "Crude Oil WTI", "Gold", "USDJPY"],
         cams=["ir-tehran", "iq-baghdad", "iq-basra"], tv=["iranintl", "bbcpersian", "aljazeera"]),
    dict(id="redsea", name="Laut Merah · Bab el-Mandeb · Suez", lat=20.0, lon=39.0, radius=1300, prior=2.6, choke="redsea",
         kw=["red sea", "houthi", "bab el-mandeb", "bab al-mandab", "gulf of aden", "suez", "aden", "hodeidah", "yemen", "eilat"],
         places=["yemen", "houthi", "egypt", "somalia"], countries=["Yemen", "Egypt", "Eritrea", "Djibouti", "Somalia"],
         assets=["Brent Oil", "Crude Oil WTI", "Gold", "Wheat"],
         cams=["eg-suez", "eg-port-said", "sa-jeddah", "jo-aqaba", "il-eilat", "dj-djibouti", "ye-aden", "ye-sanaa"],
         tv=["aljazeera", "alqahera", "alarabiya", "skynewsarabia"]),
    dict(id="levant", name="Israel · Gaza · Lebanon", lat=32.0, lon=35.2, radius=450, prior=2.0, choke=None,
         kw=["israel", "israeli", "gaza", "hamas", "hezbollah", "lebanon", "beirut", "west bank", "idf", "netanyahu", "jerusalem", "tel aviv", "syria", "damascus"],
         places=["israel", "gaza", "west bank", "lebanon", "beirut", "syria", "jordan"], countries=["Israel", "Palestine", "Lebanon", "Syria", "Jordan"],
         assets=["Gold", "Brent Oil", "US500", "USDJPY"],
         cams=["il-jerusalem", "il-tel-aviv", "lb-beirut", "il-haifa", "jo-amman", "sy-damascus"], tv=["i24en", "aljazeera", "kan11", "ajarabic"]),
    dict(id="gulf", name="Arab Saudi · OPEC", lat=24.7, lon=46.7, radius=900, prior=1.4, choke=None,
         kw=["opec", "opec+", "saudi", "aramco", "riyadh", "oil output", "production cut", "abdulaziz bin salman"],
         places=["saudi"], countries=["Saudi Arabia"], assets=["Brent Oil", "Crude Oil WTI", "USDCAD"],
         cams=["sa-riyadh", "sa-jeddah", "sa-mecca"], tv=["asharqbiz", "alarabiya", "asharq", "aljazeera"]),
    dict(id="ukraine", name="Ukraina · Laut Hitam", lat=48.5, lon=33.0, radius=900, prior=2.0, choke="blacksea",
         kw=["ukraine", "ukrainian", "kyiv", "kiev", "kharkiv", "odesa", "odessa", "zaporizhzhia", "donbas", "donetsk", "crimea", "black sea", "zelensky"],
         places=["ukraine", "kyiv", "kharkiv", "odesa", "crimea"], countries=["Ukraine"],
         assets=["Wheat", "Natural Gas", "Corn", "EURUSD", "Gold"],
         cams=["ua-kyiv", "ua-odesa", "ua-kharkiv", "ua-lviv", "ge-batumi"], tv=["uatv", "espreso", "dw", "euronews", "currenttime"]),
    dict(id="russia", name="Rusia", lat=55.75, lon=37.6, radius=1500, prior=1.5, choke=None,
         kw=["russia", "russian", "moscow", "kremlin", "putin", "st petersburg", "novorossiysk", "rosneft", "gazprom"],
         places=["russia", "moscow", "belarus"], countries=["Russia", "Belarus"], assets=["Brent Oil", "Natural Gas", "Wheat", "Gold", "EURUSD"],
         cams=["ru-moscow", "ru-st-petersburg", "by-minsk"], tv=["currenttime", "tvrain", "dw"]),
    dict(id="bosphorus", name="Turki · Selat Bosporus", lat=41.1, lon=29.05, radius=600, prior=1.2, choke="bosphorus",
         kw=["bosphorus", "bosporus", "dardanelles", "istanbul", "turkey", "turkish", "erdogan", "ankara", "lira"],
         places=["turkey"], countries=["Turkey"], assets=["USDTRY", "Wheat", "Brent Oil"],
         cams=["tr-bosphorus", "tr-istanbul", "tr-ankara"], tv=["trtworld", "trthaber", "ntvtr", "cnnturk"]),
    dict(id="taiwan", name="Selat Taiwan", lat=24.5, lon=119.5, radius=500, prior=2.5, choke="taiwan",
         kw=["taiwan", "taipei", "taiwan strait", "kinmen", "lai ching-te", "tsmc", "pla drills"],
         places=["taiwan"], countries=["Taiwan"], assets=["US100", "TWII", "USDJPY", "Gold", "AUDUSD"],
         cams=["tw-taipei", "tw-kaohsiung", "tw-keelung"], tv=["taiwanplus", "tvbs", "setnews", "ebc"]),
    dict(id="scs", name="Laut Cina Selatan", lat=12.0, lon=115.0, radius=1200, prior=1.2, choke=None,
         kw=["south china sea", "spratly", "scarborough", "second thomas shoal", "paracel", "philippine coast guard", "west philippine sea"],
         places=["philippines", "vietnam"], countries=["Philippines", "Vietnam"], assets=["USDCNY", "AUDUSD", "Gold"],
         cams=["ph-manila", "vn-ho-chi-minh", "hk-hong-kong"], tv=["abscbn", "gma", "cna"]),
    dict(id="korea", name="Semenanjung Korea", lat=37.5, lon=127.5, radius=500, prior=1.2, choke=None,
         kw=["north korea", "pyongyang", "kim jong", "dmz", "korean peninsula", "south korea", "seoul", "busan"],
         places=["north korea", "south korea"], countries=["North Korea", "South Korea"], assets=["KOSPI", "USDJPY", "Gold"],
         cams=["kr-seoul", "kr-busan"], tv=["arirang", "ytn", "yonhap"]),
    dict(id="china", name="China · Hong Kong", lat=31.2, lon=118.0, radius=1500, prior=1.5, choke=None,
         kw=["china", "chinese", "beijing", "xi jinping", "pboc", "shanghai", "shenzhen", "hong kong", "yuan"],
         places=["china", "beijing", "hong kong"], countries=["China"], assets=["USDCNY", "HK50", "CSI300", "Copper", "AUDUSD"],
         cams=["cn-shanghai", "hk-hong-kong", "cn-beijing", "cn-shenzhen"], tv=["cgtn", "cna"]),
    dict(id="japan", name="Jepang", lat=35.68, lon=139.7, radius=900, prior=1.2, choke=None,
         kw=["japan", "japanese", "tokyo", "bank of japan", "boj", "ueda", "nikkei", "osaka", "takaichi"],
         places=["japan"], countries=["Japan"], assets=["USDJPY", "Nikkei225", "EURJPY"],
         cams=["jp-tokyo", "jp-osaka", "jp-yokohama"], tv=["nhkworld", "weathernews", "tbs", "ann"]),
    dict(id="india", name="India · Pakistan", lat=26.0, lon=74.0, radius=1400, prior=1.0, choke=None,
         kw=["india", "indian", "new delhi", "mumbai", "modi", "rbi", "pakistan", "islamabad", "karachi", "kashmir"],
         places=["india", "pakistan", "kashmir"], countries=["India", "Pakistan"], assets=["USDINR", "NIFTY50", "SENSEX", "Gold"],
         cams=["in-mumbai", "in-new-delhi", "pk-karachi", "pk-islamabad"], tv=["wion", "ndtv", "indiatoday", "cnbctv18", "geonews"]),
    dict(id="malacca", name="Selat Malaka · Singapura", lat=2.5, lon=101.5, radius=600, prior=1.0, choke="malacca",
         kw=["malacca", "singapore strait", "singapore", "straits of malacca"],
         places=["singapore", "malaysia"], countries=["Singapore", "Malaysia"], assets=["USDSGD", "STI", "Brent Oil"],
         cams=["sg-singapore", "my-kuala-lumpur"], tv=["cna", "awani"]),
    dict(id="indonesia", name="Indonesia", lat=-6.2, lon=106.8, radius=1800, prior=1.0, choke=None,
         kw=["indonesia", "indonesian", "jakarta", "prabowo", "bank indonesia", "rupiah", "ihsg", "danantara"],
         places=["indonesia", "jakarta", "papua"], countries=["Indonesia"], assets=["USDIDR", "IDX Composite", "IDX LQ45", "Gold"],
         cams=["id-jakarta", "id-surabaya", "id-bali"], tv=["cnbcid", "kompastv", "idx", "metrotv", "tvone"]),
    dict(id="usa", name="AS · Washington & Wall Street", lat=38.9, lon=-77.0, radius=1200, prior=1.5, choke=None,
         kw=["white house", "pentagon", "congress", "capitol", "trump", "government shutdown", "federal reserve", "powell", "fomc", "treasury", "us senate", "wall street"],
         places=["usa", "u.s.", "united states", "washington"], countries=["United States of America"],
         assets=["USD Index", "US500", "US100", "US 10Y", "Gold"],
         cams=["us-washington", "us-wall-street", "us-times-square", "us-chicago"], tv=["cnbc", "bloomberg", "foxbiz", "cspan", "yahoo"]),
    dict(id="europe", name="Eropa · ECB", lat=50.1, lon=8.7, radius=900, prior=1.0, choke=None,
         kw=["ecb", "lagarde", "eurozone", "euro area", "brussels", "european commission", "frankfurt", "bundesbank", "germany", "berlin", "paris", "macron", "merz"],
         places=["germany", "france", "belgium", "paris", "italy", "spain"], countries=["Germany", "France", "Belgium", "Italy", "Spain"],
         assets=["EURUSD", "DAX30", "EU50", "CAC40"],
         cams=["de-frankfurt", "be-brussels", "fr-paris", "de-berlin", "it-milan"], tv=["dw", "euronews", "france24", "welt", "bfmbiz"]),
    dict(id="uk", name="Inggris · London", lat=51.5, lon=-0.12, radius=500, prior=0.8, choke=None,
         kw=["britain", "british", "london", "bank of england", "boe", "downing street", "starmer", "reeves", "gilts", "sterling"],
         places=["uk", "britain", "london"], countries=["United Kingdom"], assets=["GBPUSD", "FTSE100", "EURGBP"],
         cams=["gb-london", "gb-london-city"], tv=["sky", "bbcnews", "gbnews", "timesradio"]),
    dict(id="baltic", name="Laut Baltik · Selat Denmark", lat=57.5, lon=18.0, radius=800, prior=0.8, choke="danish",
         kw=["baltic", "danish straits", "gulf of finland", "kaliningrad", "undersea cable", "nord stream", "estonia", "finland"],
         places=["finland", "sweden", "denmark", "norway"], countries=["Finland", "Estonia", "Denmark", "Sweden", "Latvia", "Lithuania"],
         assets=["Natural Gas", "EURUSD"], cams=["dk-copenhagen", "ee-tallinn", "fi-helsinki", "se-stockholm", "pl-gdansk"], tv=["euronews", "dw"]),
    dict(id="panama", name="Terusan Panama", lat=9.1, lon=-79.7, radius=400, prior=0.8, choke="panama",
         kw=["panama canal", "panama"], places=["panama"], countries=["Panama"], assets=["Soybeans", "Natural Gas", "Corn"],
         cams=["pa-canal", "pa-panama-city"], tv=["cnnee", "ntn24"]),
    dict(id="venezuela", name="Venezuela · Karibia", lat=10.5, lon=-66.9, radius=900, prior=0.8, choke=None,
         kw=["venezuela", "caracas", "maduro", "pdvsa", "caribbean"], places=["venezuela", "cuba"], countries=["Venezuela", "Cuba"],
         assets=["Crude Oil WTI", "Brent Oil"], cams=["ve-caracas", "cu-havana", "pr-san-juan"], tv=["ntn24", "cnnee"]),
    dict(id="latam", name="Amerika Latin", lat=-15.0, lon=-55.0, radius=3500, prior=0.6, choke=None,
         kw=["brazil", "brasil", "lula", "argentina", "milei", "mexico", "sheinbaum", "banxico", "copom"],
         places=["brazil", "argentina", "mexico", "chile", "colombia", "peru"], countries=["Brazil", "Argentina", "Mexico", "Chile"],
         assets=["USDMXN", "BOVESPA", "Soybeans", "Coffee", "Copper"],
         cams=["br-sao-paulo", "ar-buenos-aires", "mx-mexico-city", "br-rio-de-janeiro", "cl-santiago"], tv=["cnnbrasil", "tn", "milenio", "infomoney"]),
    dict(id="africa", name="Afrika (Nigeria · Afsel · Sahel · Sudan)", lat=2.0, lon=20.0, radius=4000, prior=0.6, choke=None,
         kw=["nigeria", "lagos", "south africa", "johannesburg", "rand", "sahel", "mali", "niger", "sudan", "khartoum", "ethiopia", "congo", "drc"],
         places=["nigeria", "south africa", "sudan", "ethiopia", "congo", "drc", "mali", "niger"], countries=["Nigeria", "South Africa", "Sudan", "Ethiopia", "Dem. Rep. Congo"],
         assets=["USDZAR", "Gold", "Platinum", "Cocoa", "Brent Oil"],
         cams=["ng-lagos", "za-johannesburg", "za-cape-town", "ke-nairobi"], tv=["africanews", "channelstv", "arise", "enca", "sabc"]),
]
ZONE = {z["id"]: z for z in ZONES}

# urutan default dinding webcam bila belum ada zona panas (pasar tenang): titik strategis paling sering mengguncang pasar
DEFAULT_CAMS = ["ae-fujairah", "il-jerusalem", "tw-taipei", "ua-kyiv", "tr-bosphorus", "us-wall-street", "eg-suez", "sg-singapore"]


def search_blob(*parts):
    """Teks kecil untuk pencarian katalog (nama, negara, kota, tag)."""
    return " ".join(str(p) for p in parts if p).lower()
