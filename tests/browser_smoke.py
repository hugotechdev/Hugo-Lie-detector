"""Optional Playwright UI smoke test against a dedicated fictional staging server."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
base=os.getenv('TIA_TEST_URL','http://127.0.0.1:8765')
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage'])
 page=b.new_page(viewport={'width':1440,'height':900})
 page.on('pageerror',lambda e:print('PAGE ERROR',e))
 page.goto(base)
 page.locator('#loginForm input[name=username]').fill(os.getenv('TIA_TEST_USER','hugotech'))
 page.locator('#loginForm input[name=password]').fill(os.getenv('TIA_TEST_PASSWORD','demo-local-test-password'))
 page.locator('#signIn').click()
 page.locator('#workspace').wait_for(state='visible')
 page.locator('#view .hero').wait_for()
 page.get_by_role('button',name='SW / EN').click()
 page.get_by_role('heading',name='Intelligence workspace').wait_for()
 page.screenshot(path='/tmp/tia-dashboard.png',full_page=True)
 page.get_by_role('button',name='+ New investigation').click()
 page.locator('#dialog input[name=title]').fill('Fictional browser case')
 page.locator('#dialog textarea[name=description]').fill('Test evidence only')
 page.get_by_role('button',name='Create case').click()
 page.get_by_role('heading',name='Fictional browser case').wait_for()
 for text in ['I left the office at 17:00','I arrived home at 16:30']:
  page.get_by_role('button',name='+ Add statement').click()
  page.locator('#dialog textarea[name=text]').fill(text)
  page.locator('#dialog input[name=source]').fill('Fictional interview')
  page.locator('#dialog input[name=speaker]').fill('A')
  page.locator('#dialog input[name=event_date]').fill('2026-12-20')
  page.get_by_role('button',name='Save statement').click()
  page.get_by_role('heading',name=text,exact=True).wait_for()
 page.get_by_role('button',name='Open AI analysis').click()
 page.get_by_role('button',name='Run analysis').click()
 page.get_by_text('Arrival time is earlier than departure time',exact=False).wait_for()
 page.screenshot(path='/tmp/tia-analysis.png',full_page=True)
 # Every navigation route should display a valid page.
 for name in ['Interviews','Evidence','Reports','Knowledge','Account','Administration','AI Assistant']:
  page.locator('#navigation').get_by_role('button',name=name,exact=False).click()
  page.locator('#view h1').wait_for()
  assert not page.locator('#view').inner_text().startswith('Loading')
 page.locator('#navigation').get_by_role('button',name='Dashboard').click();page.locator('#view .hero').wait_for()
 page.set_viewport_size({'width':390,'height':844})
 page.screenshot(path='/tmp/tia-mobile.png',full_page=True)
 assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'Mobile overflow'
 page.get_by_role('button',name='Log out').click();page.locator('#loginForm').wait_for()
 b.close()
 print('Browser flow passed: login, language, create case, add statements, analyze, menu navigation, mobile viewport, logout.')
