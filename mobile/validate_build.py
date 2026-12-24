"""Reject misconfigured URLs, and reject tags that do not match app versions."""
import os, re
from pathlib import Path
from urllib.parse import urlparse
u=urlparse(os.environ.get('TIA_URL',''))
assert u.scheme=='https' and u.hostname and not u.username and not u.password and not u.query and not u.fragment and u.path in ('','/'), 'Set HLD_BACKEND_URL to the HTTPS backend root'
v=re.search(r'^version: (\d+\.\d+\.\d+)\+(\d+)$',Path('mobile/pubspec.yaml').read_text(),re.M)
assert v,'Invalid app version'
if os.getenv('GITHUB_REF_TYPE')=='tag':
    assert os.environ['GITHUB_REF_NAME']=='v'+v.group(1),'Tag must match mobile version'
