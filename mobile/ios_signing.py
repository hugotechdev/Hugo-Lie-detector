"""Configure generated Runner target for an existing Apple distribution profile."""
import os, sys, re, plistlib
from pathlib import Path
dest=Path(sys.argv[1])
profile=Path(sys.argv[2])
data=plistlib.loads(profile.read_bytes())
team=data['TeamIdentifier'][0]
app_id=data['Entitlements']['application-identifier']
bundle=app_id.split('.',1)[1]
assert '*' not in bundle and team==os.environ['HLD_APPLE_TEAM_ID'],'Use the explicit profile for the intended Apple app'
p=dest/'ios/Runner.xcodeproj/project.pbxproj'
s=p.read_text()
def patch(m):
    block=m.group(0)
    if not re.search(r'PRODUCT_BUNDLE_IDENTIFIER = [^;]+;',block) or 'INFOPLIST_FILE = Runner/Info.plist;' not in block:
        return block
    block=re.sub(r'PRODUCT_BUNDLE_IDENTIFIER = [^;]+;',f'PRODUCT_BUNDLE_IDENTIFIER = {bundle};',block)
    block=re.sub(r'(?m)^\s*(CODE_SIGN_STYLE|DEVELOPMENT_TEAM|PROVISIONING_PROFILE_SPECIFIER|CODE_SIGN_IDENTITY) = [^;]+;','',block)
    return block.replace('buildSettings = {',f'buildSettings = {{\n\t\t\t\tCODE_SIGN_STYLE = Manual;\n\t\t\t\tDEVELOPMENT_TEAM = {team};\n\t\t\t\tPROVISIONING_PROFILE_SPECIFIER = "{data["Name"].replace(chr(34),chr(92)+chr(34))}";\n\t\t\t\tCODE_SIGN_IDENTITY = "Apple Distribution";',1)
updated=re.sub(r'buildSettings = \{.*?\n\s*\};',patch,s,flags=re.S)
assert updated!=s,'Runner signing configuration not found'
p.write_text(updated)
export={'method':'app-store-connect','teamID':team,'signingStyle':'manual','signingCertificate':'Apple Distribution','provisioningProfiles':{bundle:data['Name']},'manageAppVersionAndBuildNumber':False}
(dest/'ExportOptions.plist').write_bytes(plistlib.dumps(export))
