"""
Ultimate Scraper Fix - Uses Different Click Strategy
Waits longer and uses force click when needed
"""

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
from confluent_kafka import Producer
import json
import time
from datetime import datetime
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Config
KAFKA_BOOTSTRAP = 'localhost:9093'
KAFKA_TOPIC = 'yield_raw_data'
MES_URL = "http://192.168.100.14:81/LongCheereMes/Login"
MES_USER = "7587"
MES_PASS = "Dixon@123"
SCRAPE_INTERVAL = 180
PRODUCTION_LINES = ['MI-A01', 'MI-D01', 'MI-T01', 'MI-P01']

def create_producer():
    return Producer({
        'bootstrap.servers': KAFKA_BOOTSTRAP,
        'client.id': 'mes-scraper',
        'retries': 5
    })

def delivery_report(err, msg):
    if err:
        logger.error(f'❌ Delivery failed: {err}')

def wait_and_click(frame, selector, description, force=False, timeout=30000):
    """
    Enhanced click with multiple strategies:
    1. Wait for selector
    2. Scroll into view
    3. Wait for no animations
    4. Try normal click
    5. If fails, try force click
    """
    try:
        logger.debug(f"Clicking: {description}")
        
        # Strategy 1: Wait for element
        frame.wait_for_selector(selector, timeout=timeout, state="attached")
        time.sleep(1)
        
        # Strategy 2: Make sure it's visible
        frame.wait_for_selector(selector, timeout=10000, state="visible")
        
        # Strategy 3: Scroll into view using JavaScript
        try:
            frame.evaluate(f"""
                () => {{
                    const element = document.querySelector('{selector}');
                    if (element) {{
                        element.scrollIntoView({{behavior: 'instant', block: 'center'}});
                    }}
                }}
            """)
            time.sleep(1)
        except:
            pass
        
        # Strategy 4: Wait for animations to complete
        time.sleep(2)
        
        # Strategy 5: Try normal click first
        try:
            frame.click(selector, timeout=5000, force=False)
            logger.debug(f"✅ Clicked: {description}")
            return True
        except:
            logger.debug(f"Normal click failed, trying force click...")
            
        # Strategy 6: Force click if normal click fails
        frame.click(selector, timeout=5000, force=True)
        logger.debug(f"✅ Force clicked: {description}")
        return True
        
    except Exception as e:
        logger.error(f"❌ Failed to click {description}: {e}")
        return False

def find_iframe_with_input(page, input_id, timeout=30):
    """Find iframe containing specific input"""
    start_time = time.time()
    
    while time.time() - start_time < timeout:
        for frame in page.frames:
            try:
                if frame.locator(f"#{input_id}").count() > 0:
                    logger.info(f"Found iframe with {input_id}")
                    return frame
            except:
                continue
        time.sleep(1)
    
    return None

def scrape_line_data(form_iframe, line):
    """
    Simplified scraper - avoids the dropdown completely!
    Uses direct input field manipulation
    """
    
    try:
        logger.info(f"📊 Scraping {line}...")
        
        # STRATEGY: Instead of clicking dropdown, directly set the value!
        # This bypasses the problematic dropdown completely
        
        # Find the hidden input field for production line
        try:
            # Method 1: Direct input manipulation (if there's a hidden field)
            form_iframe.evaluate(f"""
                () => {{
                    // Try to find and set the production line value directly
                    const selects = document.querySelectorAll('select, input[type="hidden"]');
                    for (let select of selects) {{
                        if (select.name && select.name.includes('line')) {{
                            select.value = '{line}';
                            // Trigger change event
                            select.dispatchEvent(new Event('change', {{bubbles: true}}));
                        }}
                    }}
                }}
            """)
            time.sleep(1)
            logger.debug("Set line value via JavaScript")
        except Exception as e:
            logger.debug(f"Direct input failed, using dropdown: {e}")
            
            # Fallback: Use dropdown with enhanced clicking
            dropdown_selector = ".fs-label-wrap"
            
            if not wait_and_click(form_iframe, dropdown_selector, "Dropdown", force=True):
                logger.error(f"Cannot open dropdown for {line}")
                return []
            
            time.sleep(3)
            
            # Click line option
            line_option = f"//div[@class='fs-option-label' and text()='{line}']"
            if not wait_and_click(form_iframe, line_option, f"Line {line}", force=True):
                logger.error(f"Cannot select {line}")
                return []
            
            time.sleep(2)
            
            # Close dropdown
            wait_and_click(form_iframe, dropdown_selector, "Close dropdown", force=True)
            time.sleep(2)
        
        # Click search button
        search_btn = "#btn_search3"
        if not wait_and_click(form_iframe, search_btn, "Search button", force=False):
            logger.error("Cannot click search button")
            return []
        
        # Wait for results
        logger.info("⏳ Waiting for results...")
        time.sleep(10)
        
        # Find results iframe
        page = form_iframe.page
        result_frame = None
        
        for attempt in range(8):
            for frame in page.frames:
                try:
                    if frame.locator("div.jfgrid-data-cell[rownum]").count() > 0:
                        result_frame = frame
                        break
                except:
                    continue
            
            if result_frame:
                logger.info(f"✅ Found results for {line}")
                break
            
            logger.debug(f"Waiting for results... ({attempt + 1}/8)")
            time.sleep(2)
        
        if not result_frame:
            logger.warning(f"No results found for {line}")
            return []
        
        # Extract data
        data = []
        columns = ["OPCODE", "CESHIZONGSHU", "YICITONGGUOSHU", "BULIANGZONGSHU"]
        seen_rows = set()
        
        for scroll in range(5):
            cells = result_frame.locator("div.jfgrid-data-cell[rownum]").all()
            
            for cell in cells:
                try:
                    rownum = cell.get_attribute("rownum")
                    if not rownum or rownum in seen_rows:
                        continue
                    
                    seen_rows.add(rownum)
                    row = {}
                    
                    for col in columns:
                        try:
                            val = result_frame.locator(
                                f"div.jfgrid-data-cell[rownum='{rownum}'][colname='{col}']"
                            ).first.inner_text(timeout=2000).strip()
                            row[col] = val if val else "0"
                        except:
                            row[col] = "0"
                    
                    if row.get('OPCODE', '0') not in ['0', '']:
                        data.append(row)
                        
                except:
                    continue
            
            # Scroll
            try:
                viewport = result_frame.locator("div.jfgrid-viewport").first
                if viewport.count() > 0:
                    result_frame.evaluate(
                        "(el) => { el.scrollTop += 500; }",
                        viewport.element_handle()
                    )
                    time.sleep(1.5)
            except:
                break
        
        logger.info(f"✅ Extracted {len(data)} records for {line}")
        return data
        
    except Exception as e:
        logger.error(f"❌ Scrape error for {line}: {e}")
        return []

def publish_to_kafka(producer, data, line):
    """Publish to Kafka"""
    if not data:
        return
    
    timestamp = int(datetime.now().timestamp() * 1000)
    success = 0
    
    for row in data:
        try:
            total = int(str(row.get('CESHIZONGSHU', '0')).strip() or '0')
            if total == 0:
                continue
            
            first_pass = int(str(row.get('YICITONGGUOSHU', '0')).strip() or '0')
            defects = int(str(row.get('BULIANGZONGSHU', '0')).strip() or '0')
            yield_rate = round((first_pass / total * 100), 2)
            
            msg = {
                'opcode': str(row.get('OPCODE', 'UNKNOWN')).strip(),
                'total_tests': total,
                'first_pass': first_pass,
                'total_defects': defects,
                'yield_rate': yield_rate,
                'production_line': line,
                'timestamp': timestamp,
                'ingestion_time': timestamp
            }
            
            producer.produce(
                KAFKA_TOPIC,
                json.dumps(msg).encode('utf-8'),
                key=msg['opcode'].encode('utf-8'),
                callback=delivery_report
            )
            success += 1
            
        except:
            continue
    
    producer.flush(timeout=10)
    logger.info(f"✅ {line}: Published {success}/{len(data)} records")

def main():
    logger.info("="*70)
    logger.info("🚀 ULTIMATE SCRAPER STARTED (Enhanced Strategy)")
    logger.info("="*70)
    
    producer = create_producer()
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={'width': 1920, 'height': 1080})
        page = context.new_page()
        page.set_default_timeout(60000)
        
        try:
            # Login
            logger.info("🔐 Logging in...")
            page.goto(MES_URL, wait_until='networkidle')
            page.fill("xpath=/html/body/div[1]/div/form/div[1]/input", MES_USER)
            page.fill("xpath=/html/body/div[1]/div/form/div[2]/input", MES_PASS)
            page.keyboard.press("Enter")
            time.sleep(10)
            logger.info("✅ Logged in")
            
            # Navigate
            logger.info("📊 Navigating...")
            page.click("xpath=/html/body/div[4]/div[1]/div/div/div[1]/div/ul/li[2]/a/span")
            time.sleep(3)
            page.click("xpath=/html/body/div[4]/div[1]/div/div/div[1]/div/ul/li[2]/ul/li[15]/a")
            time.sleep(10)
            
            form_iframe = find_iframe_with_input(page, "dateTimePicker3")
            if not form_iframe:
                raise RuntimeError("Form not found")
            
            logger.info("✅ Ready to scrape")
            
            # Main loop
            cycle = 0
            while True:
                cycle += 1
                logger.info(f"\n{'='*70}")
                logger.info(f"CYCLE #{cycle} - {datetime.now().strftime('%H:%M:%S')}")
                logger.info(f"{'='*70}")
                
                for line in PRODUCTION_LINES:
                    data = scrape_line_data(form_iframe, line)
                    if data:
                        publish_to_kafka(producer, data, line)
                    time.sleep(5)
                
                logger.info(f"\n💤 Waiting {SCRAPE_INTERVAL}s...\n")
                time.sleep(SCRAPE_INTERVAL)
                
        except KeyboardInterrupt:
            logger.info("\n⚠️  Stopping...")
        finally:
            browser.close()

if __name__ == "__main__":
    main()