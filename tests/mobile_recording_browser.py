"""Real Chromium mobile viewport, fake microphone (CI). No provider call."""
import os
from playwright.sync_api import sync_playwright
base=os.getenv('TIA_TEST_URL','http://127.0.0.1:8765')
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,args=['--no-sandbox','--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream'])
    page=b.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True,permissions=['microphone','camera'])
    refused=[]
    page.on('response',lambda r:r.status>=400 and '/interviews/' in r.url and refused.append((r.status,r.url)))
    page.on('dialog',lambda d:d.accept())
    page.goto(base+"/login")
    page.locator('#loginForm input[name=username]').fill('hugotech')
    page.locator('#loginForm input[name=password]').fill('demo-local-test-password')
    page.locator('#signIn').click()
    page.locator('#view .record-launch').wait_for()
    if page.locator('#language').inner_text()=='SW / EN':
        page.locator('#language').click()
    page.get_by_role('button',name='Record audio',exact=False).click()
    page.locator('#dialog input[name=title]').fill('Synthetic mobile interview')
    page.locator('#dialog textarea[name=objective]').fill('Test interview flow')
    page.locator('#dialog input[name=interviewee]').fill('Synthetic person')
    page.get_by_role('button',name='Continue to recording').click()
    page.get_by_role('button',name='Record consent & continue').click()
    page.locator('#dialog input[name=media]').check()
    page.locator('#dialog textarea[name=statement]').fill('Synthetic authorized test audio only')
    page.get_by_role('button',name='Save permission').click()
    page.locator('.step-next').get_by_role('button',name='Continue to recording').click()
    page.get_by_role('button',name='Start recording').click()
    page.locator('.studio-v5[data-state=recording]').wait_for()
    page.wait_for_timeout(1200)
    page.get_by_role('button',name='End interview',exact=True).click()
    page.locator('.studio-done').get_by_text('Recording saved on this device',exact=True).wait_for()
    page.locator('.device-recordings .recording').wait_for()
    assert not refused, refused
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.screenshot(path='/tmp/hld-mobile-recording.png',full_page=True)
    b.close()
    print('Mobile Chromium fake microphone recording workflow passed.')
