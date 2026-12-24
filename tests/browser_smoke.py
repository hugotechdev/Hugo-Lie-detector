"""Optional Playwright UI smoke test against a dedicated fictional staging server."""
import os
from playwright.sync_api import sync_playwright
base=os.getenv('TIA_TEST_URL','http://127.0.0.1:8765')
def compact_controls(page,name):
 for width,height in [(1440,900),(390,844),(320,700)]:
  page.set_viewport_size({'width':width,'height':height})
  # The menu slides away after a resize, so give the page a moment to settle.
  fits=lambda:page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')
  for _ in range(20):
   if fits():
    break
   page.wait_for_timeout(100)
  assert fits(), f'{name}: overflow at {width}'
  result=page.evaluate("""() => {
    const nodes = [...document.querySelectorAll('#view button.primary,#view button.outline,#view button.danger,#view button.text-button,#dialogBody button.primary,#dialogBody button.outline,#dialogBody button.danger')];
    return nodes.filter(b => b.getClientRects().length).map(b => {
      const r=b.getBoundingClientRect(), s=getComputedStyle(b);
      const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d');
      ctx.font=s.font;
      const natural=ctx.measureText(b.textContent.trim()).width+parseFloat(s.paddingLeft)+parseFloat(s.paddingRight)+24;
      return {label:b.textContent.trim(),width:r.width,height:r.height,natural};
    });
  }""")
  for r in result:
   assert r['width'] <= max(100,r['natural']+30), f'{name}: stretched control {r}'
   if width<=720:
       assert r['height']>=43, f'{name}: undersized mobile control {r}'
 page.set_viewport_size({'width':1440,'height':900})

with sync_playwright() as p:
 b=p.chromium.launch(headless=True,executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage'])
 page=b.new_page(viewport={'width':1440,'height':900})
 page.on('pageerror',lambda e:print('PAGE ERROR',e))
 page.route("**/api/mobile/releases",lambda route:route.fulfill(json={"status":"ok","android":None,"ios":None}))
 page.goto(base)
 page.locator('#loginForm').wait_for()
 assert page.locator('#loginPublicLink').get_attribute('href') == '/about'
 assert page.locator('#loginDownload').get_attribute('href') == '/about#download'
 page.locator('#loginPublicLink').click()
 page.locator('#download').wait_for()
 page.get_by_text("Not published",exact=True).first.wait_for()
 assert page.locator('#androidDownload').get_attribute('href') is None
 for width in (1440,390,320):
  page.set_viewport_size({'width':width,'height':900})
  assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'), f'Public overflow at {width}px'
 page.set_viewport_size({'width':1440,'height':900})
 page.goto(base+"/login?demo=1")
 page.locator('#dialog').wait_for(state='visible')
 page.locator('#closeDialog').click()
 page.goto(base+"/login")
 page.locator('#loginForm').wait_for()
 assert page.locator('.auth-content').bounding_box()['width'] <= 460
 assert not page.locator('#otpDetails').evaluate('(e) => e.open')
 page.locator('#passwordToggle').click()
 assert page.locator('#loginPassword').get_attribute('type') == 'text'
 page.locator('#passwordToggle').click()
 assert page.locator('#loginPassword').get_attribute('type') == 'password'
 page.screenshot(path='/tmp/tia-login-desktop.png')
 page.set_viewport_size({'width':320,'height':680})
 assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'Login overflow at 320px'
 page.screenshot(path='/tmp/tia-login-mobile.png')
 page.set_viewport_size({'width':1440,'height':900})
 page.locator('#loginForm input[name=username]').fill(os.getenv('TIA_TEST_USER','hugotech'))
 page.locator('#loginForm input[name=password]').fill(os.getenv('TIA_TEST_PASSWORD','demo-local-test-password'))
 page.locator('#signIn').click()
 page.locator('#workspace').wait_for(state='visible')
 page.locator('#view .record-launch').wait_for()
 page.get_by_role('button',name='SW / EN').click()
 page.get_by_role('heading',name='Home').wait_for()
 compact_controls(page,'Home')
 page.screenshot(path='/tmp/tia-dashboard.png',full_page=True)
 page.locator('#view').get_by_role('button',name='New case',exact=False).click()
 compact_controls(page,'New case dialog')
 page.locator('#dialog input[name=title]').fill('Fictional browser case')
 page.get_by_role('button',name='Create case').click()
 page.get_by_role('heading',name='Fictional browser case').wait_for()
 compact_controls(page,'My Cases')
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
 page.get_by_text('Arrival time is earlier than departure time',exact=False).first.wait_for()
 compact_controls(page,'AI Analysis')
 page.screenshot(path='/tmp/tia-analysis.png',full_page=True)
 # Every navigation route should display a valid page.
 for name in ['Interviews','Evidence','Reports','Knowledge','Account','Administration','AI Assistant']:
  page.locator('#navigation').get_by_role('button',name=name,exact=False).click()
  page.locator('#view h1').wait_for()
  assert not page.locator('#view').inner_text().startswith('Loading')
  compact_controls(page,name)
 page.locator('#navigation').get_by_role('button',name='Home').click()
 page.locator('#view .record-launch').wait_for()
 page.set_viewport_size({'width':390,'height':844})
 page.screenshot(path='/tmp/tia-mobile.png',full_page=True)
 assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'Mobile overflow'
 page.locator('#bottomNav').get_by_role('button',name='Menu').click()
 page.locator('#drawerScrim').wait_for(state='visible')
 page.locator('#navigation').get_by_role('button',name='Log out').click()
 page.locator('#loginForm').wait_for()
 b.close()
 print('Browser flow passed: login, language, create case, add statements, analyze, menu navigation, mobile viewport, logout.')
