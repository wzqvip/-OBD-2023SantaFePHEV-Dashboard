"""Apply our proposed signal additions to the Santa Fe Hybrid signalset and reformat it.

Usage: python patch.py <in default.json> <out default.json> <schemas python dir>
"""
import json, sys
sys.path.insert(0, sys.argv[3])
from json_formatter import format_file  # noqa: E402

src, dst = sys.argv[1], sys.argv[2]
d = json.load(open(src, encoding='utf-8'))


def cmd(hdr, did):
    for c in d['commands']:
        if c['hdr'] == hdr and c['cmd'] == {'22': did}:
            return c
    raise KeyError((hdr, did))


def sig(id_, name, bix, ln, unit, path='Battery', metric=None, desc=None, **fmt):
    s = {'id': id_, 'path': path, 'fmt': {'bix': bix, 'len': ln, **fmt, 'unit': unit}, 'name': name}
    if desc:
        s['description'] = desc
    if metric:
        s['suggestedMetric'] = metric
    return s


# 1. BMS 22 0101: fields verified on a 2023 Santa Fe PHEV (same layout as the Hyundai/Kia BMS family).
c = cmd('7E4', '0101')
c['signals'] += [
    sig('SANTAFEHYB_HVBAT_CURR', 'HV battery current', 80, 16, 'amps', metric='tractionBatteryCurrent',
        desc='Positive when discharging, negative when charging.', sign=True, min=-3276.8, max=3276.7, div=10),
    sig('SANTAFEHYB_HVBAT_VDC', 'HV battery DC voltage', 96, 16, 'volts', metric='tractionBatteryVoltage',
        max=6553.5, div=10),
    sig('SANTAFEHYB_C_V_MAX', 'Maximum cell voltage', 184, 8, 'volts', max=5.1, div=50),
    sig('SANTAFEHYB_C_V_MAX_ID', 'Maximum cell voltage id', 192, 8, 'scalar', max=255,
        desc='The id of the cell with the highest voltage.'),
    sig('SANTAFEHYB_C_V_MIN', 'Minimum cell voltage', 200, 8, 'volts', max=5.1, div=50),
    sig('SANTAFEHYB_C_V_MIN_ID', 'Minimum cell voltage id', 208, 8, 'scalar', max=255,
        desc='The id of the cell with the lowest voltage.'),
    sig('SANTAFEHYB_VPWR_V2', 'Battery auxiliary voltage', 232, 8, 'volts', metric='starterBatteryVoltage',
        max=25.5, div=10, nullmin=0),
    sig('SANTAFEHYB_HVBAT_CHRG_TOT_C', 'Total charge current', 240, 32, 'ampereHours', max=429496729, div=10),
    sig('SANTAFEHYB_HVBAT_DSCH_TOT_C', 'Total discharge current', 272, 32, 'ampereHours', max=429496729, div=10),
    sig('SANTAFEHYB_HVBAT_CHRG_TOT_E', 'Total charge energy', 304, 32, 'kilowattHours', max=429496729, div=10),
    sig('SANTAFEHYB_HVBAT_DSCH_TOT_E', 'Total discharge energy', 336, 32, 'kilowattHours', max=429496729, div=10),
    sig('SANTAFEHYB_DRIVE_TIME', 'Total operating time', 368, 32, 'seconds', path='Stats', max=4294967295),
]

# 2. BMS 22 0104: the plug-in hybrid's 96-cell pack reports cells 73-96 here; the hybrid's 72-cell pack
#    sends zeros, which nullmin turns into "no value".
c = cmd('7E4', '0104')
for n in range(73, 97):
    c['signals'].append({
        'id': 'SANTAFEHYB_HVBAT_CMU%03d_VOLT' % n,
        'path': 'Battery.Modules.%03d' % n,
        'fmt': {'bix': 32 + 8 * (n - 65), 'len': 8, 'max': 4.2, 'min': 2.8, 'div': 50, 'nullmin': 0, 'unit': 'volts'},
        'name': 'HV battery module %03d voltage' % n,
    })

# 3. TCM 22 01A0: describe what the turbine speed means on this powertrain.
c = cmd('7E1', '01A0')
for s in c['signals']:
    if s['id'] == 'SFHEV_TURBINE_SPEED_7E1':
        s['description'] = ('Transmission input shaft speed. The traction motor sits on the input shaft, so this is '
                            'also the drive motor speed; it equals engine RPM only while the engine clutch is closed.')

# 4. Model year 2023 is now confirmed for these commands (test cases added).
for hdr, did in (('7E1', '01A0'), ('7E4', '0111')):
    c = cmd(hdr, did)
    assert c['dbgfilter'] == {'to': 2020, 'from': 2022}, c['dbgfilter']
    c['dbgfilter'] = {'to': 2020, 'years': [2022], 'from': 2024}

open(dst, 'w', encoding='utf-8', newline='\n').write(json.dumps(d, indent=2, ensure_ascii=False))
formatted = format_file(dst)
open(dst, 'w', encoding='utf-8', newline='\n').write(formatted)
print('patched')
