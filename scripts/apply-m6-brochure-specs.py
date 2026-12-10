#!/usr/bin/env python3
"""Apply the brochure spec to the redesigned M6S and M6L (Dec 2026).

The agency confirmed the new M6 follows the 29 Sep brochure. Where the
brochure is clear and differs from the catalogue, this sets:
  - sterilisation: Plasma (was UV disinfection); the ioniser stays
  - eco mode: yes
  - feature icons: UV icon dropped (no plasma icon was supplied), eco mode added
  - description: reworded to match
Blower and pole counts, and the catalogue-only features (bidirectional
protection, function display, ultra-thin, ioniser), are left as they are
pending the client (round 3 questions). Prices, SKUs and images are untouched.

Usage: SHOP=orlant-gujfiai0.myshopify.com python3 scripts/apply-m6-brochure-specs.py
"""
import json, os, sys, urllib.request

SHOP = os.environ.get('SHOP') or sys.exit('SHOP env var required.')
API = os.environ.get('API_VERSION', '2026-07')
TOKEN = open(os.path.expanduser(os.environ.get('TOKEN_FILE', '~/.orlant-admin-token'))).read().strip()


def gql(q, v=None):
    req = urllib.request.Request(
        f'https://{SHOP}/admin/api/{API}/graphql.json',
        data=json.dumps({'query': q, 'variables': v or {}}).encode(),
        headers={'X-Shopify-Access-Token': TOKEN, 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req) as r:
        out = json.load(r)
    if 'errors' in out:
        sys.exit('GraphQL error: ' + json.dumps(out['errors'], indent=2))
    return out['data']


COMMON_LIFT = ['lifting-height-control', 'one-touch-rising']
FEATURES = {
    'm6l': ['ec-blowers-high-speed', 'ec-blowers-6', 'cross-flow-wind', 'ptc-heater-4', 'double-layer-frame',
            'negative-oxygen-anion', *COMMON_LIFT, 'overweight-alarm-55kg', 'eco-mode', 'voice-control',
            'app-monitoring', 'led-panel-light-3-tone'],
    'm6s': ['ec-blowers-high-speed', 'ec-blowers-4', 'cross-flow-wind', 'ptc-heater-4', 'double-layer-frame',
            'negative-oxygen-anion', *COMMON_LIFT, 'overweight-alarm-55kg', 'eco-mode', 'voice-control',
            'app-monitoring', 'led-panel-light-3-tone'],
}
SPEC = {'m6l': (1410, 2270, 6), 'm6s': (1110, 1770, 4)}

ids = {n['handle']: n['id'] for n in
       gql('{metaobjects(type:"orlant_feature",first:100){nodes{id handle}}}')['metaobjects']['nodes']}

for handle, icons in FEATURES.items():
    missing = [h for h in icons if h not in ids]
    if missing:
        sys.exit(f'feature entries missing: {missing}')
    pid = gql('query($h:String!){productByHandle(handle:$h){id}}', {'h': handle})['productByHandle']['id']
    lo, hi, ec = SPEC[handle]
    desc = (f'<p>Ceiling-mounted smart drying rack with a double-layer frame. Poles extend from {lo} to {hi} mm '
            f'and the rack carries up to 55 kg.</p>'
            f'<p>{ec} EC blowers and 4 PTC heaters dry the load, with plasma sterilisation and an ioniser, '
            f'and an eco mode. Control it by voice or from the app.</p>')
    errs = gql('''mutation($m:[MetafieldsSetInput!]!){metafieldsSet(metafields:$m){userErrors{field message}}}''', {'m': [
        {'ownerId': pid, 'namespace': 'orlant', 'key': 'sterilisation', 'type': 'single_line_text_field', 'value': 'Plasma'},
        {'ownerId': pid, 'namespace': 'orlant', 'key': 'eco_mode', 'type': 'boolean', 'value': 'true'},
        {'ownerId': pid, 'namespace': 'orlant', 'key': 'features', 'type': 'list.metaobject_reference',
         'value': json.dumps([ids[h] for h in icons])},
    ]})['metafieldsSet']['userErrors']
    if errs:
        sys.exit(f'{handle}: {errs}')
    r = gql('mutation($p:ProductUpdateInput!){productUpdate(product:$p){userErrors{message}}}',
            {'p': {'id': pid, 'descriptionHtml': desc}})['productUpdate']
    if r['userErrors']:
        sys.exit(f'{handle}: {r["userErrors"]}')
    print(f'  {handle}: plasma sterilisation, eco mode, {len(icons)} feature icons, description updated')
