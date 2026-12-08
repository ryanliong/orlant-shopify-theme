#!/usr/bin/env python3
"""Replace a product's images with the prepared gallery in orlant-assets/web/<handle>.

Uploads the new images first, waits until Shopify has processed them, and
only then deletes the previous media, so the page is never left empty.
Touches nothing else on the product (title, price, metafields unchanged).

Usage:
    SHOP=orlant-gujfiai0.myshopify.com python3 scripts/replace-product-media.py m6l m6s
    VIEWS="rack lowered|poles extended|front view|..." to describe each image in
    gallery order for the alt text (optional; defaults to the product title).

Requires Admin API scopes: write_products, write_files.
"""
import json, os, subprocess, sys, time, urllib.request

SHOP = os.environ.get('SHOP') or sys.exit('SHOP env var required.')
API = os.environ.get('API_VERSION', '2026-07')
TOKEN = open(os.path.expanduser(os.environ.get('TOKEN_FILE', '~/.orlant-admin-token'))).read().strip()
ASSETS = os.path.expanduser(os.environ.get('ASSETS', '~/Documents/shopify/orlant-assets'))
VIEWS = [v.strip() for v in os.environ.get('VIEWS', '').split('|') if v.strip()]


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


def stage(path):
    mime = 'image/png' if path.endswith('.png') else 'image/jpeg'
    t = gql('''mutation($i:[StagedUploadInput!]!){stagedUploadsCreate(input:$i){
                stagedTargets{url resourceUrl parameters{name value}} userErrors{message}}}''',
            {'i': [{'resource': 'IMAGE', 'filename': os.path.basename(path), 'mimeType': mime,
                    'httpMethod': 'POST', 'fileSize': str(os.path.getsize(path))}]})['stagedUploadsCreate']['stagedTargets'][0]
    cmd = ['curl', '-s', '-o', '/dev/null', '-w', '%{http_code}', '-X', 'POST', t['url']]
    for p in t['parameters']:
        cmd += ['-F', f'{p["name"]}={p["value"]}']
    cmd += ['-F', f'file=@{path}']
    if subprocess.run(cmd, capture_output=True, text=True).stdout.strip() not in ('200', '201', '204'):
        sys.exit(f'upload failed: {path}')
    return t['resourceUrl']


MEDIA = 'query($id:ID!){product(id:$id){media(first:50){nodes{id status alt}}}}'

for handle in sys.argv[1:]:
    p = gql('query($h:String!){productByHandle(handle:$h){id title}}', {'h': handle})['productByHandle']
    if not p:
        sys.exit(f'no product {handle}')
    folder = f'{ASSETS}/web/{handle}'
    files = sorted(f for f in os.listdir(folder) if f.lower().endswith(('.png', '.jpg')))
    old = [n['id'] for n in gql(MEDIA, {'id': p['id']})['product']['media']['nodes']]
    media = []
    for i, f in enumerate(files):
        view = VIEWS[i] if i < len(VIEWS) else ''
        media.append({'originalSource': stage(f'{folder}/{f}'), 'mediaContentType': 'IMAGE',
                      'alt': f"{p['title']}, {view}" if view else p['title']})
    r = gql('''mutation($p:ID!,$m:[CreateMediaInput!]!){productCreateMedia(productId:$p,media:$m){
               media{id} mediaUserErrors{message}}}''', {'p': p['id'], 'm': media})['productCreateMedia']
    if r['mediaUserErrors']:
        sys.exit(f'{handle}: {r["mediaUserErrors"]}')
    new = {m['id'] for m in r['media']}
    for _ in range(60):
        nodes = gql(MEDIA, {'id': p['id']})['product']['media']['nodes']
        states = {n['id']: n['status'] for n in nodes if n['id'] in new}
        if any(s == 'FAILED' for s in states.values()):
            sys.exit(f'{handle}: a new image failed processing; old images left in place')
        if states and all(s == 'READY' for s in states.values()):
            break
        time.sleep(2)
    else:
        sys.exit(f'{handle}: new images still processing after 2 minutes; old images left in place')
    if old:
        gql('mutation($p:ID!,$m:[ID!]!){productDeleteMedia(productId:$p,mediaIds:$m){deletedMediaIds mediaUserErrors{message}}}',
            {'p': p['id'], 'm': old})
    print(f'  {handle:<5} {len(files)} new images live, {len(old)} previous removed')
