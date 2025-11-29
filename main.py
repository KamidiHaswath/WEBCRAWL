import json
import time
import random
import logging
import string
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from datetime import datetime

class MichiganBusinessCrawler:
    def __init__(self, headless=False):
        self.setup_logging()
        self.driver = self.setup_driver(headless)
        self.wait = WebDriverWait(self.driver, 25)
        self.all_businesses = []
        
    def setup_logging(self):
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('michigan_crawler.log'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
        
    def setup_driver(self, headless):
        chrome_options = Options()
        if headless:
            chrome_options.add_argument("--headless")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
        chrome_options.add_argument("--window-size=1920,1080")
        
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=chrome_options)
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        return driver
    
    def random_delay(self, min_seconds=3, max_seconds=7):
        time.sleep(random.uniform(min_seconds, max_seconds))
        
    def navigate_to_search_page(self):
        self.logger.info("🚀 Navigating to Michigan Business Search page...")
        self.driver.get("https://mibusinessregistry.lara.state.mi.us/search/business")
        self.random_delay(4, 8)
        
        try:
            # Wait for page to load completely
            self.wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))
            return True
        except Exception as e:
            self.logger.error(f"❌ Failed to load search page: {e}")
            return False
    
    def perform_search(self, search_term):
        self.logger.info(f"🔍 Searching for: '{search_term}'")
        
        try:
            # Find search input using multiple possible selectors
            search_input = None
            selectors = [
                "input[placeholder*='search' i]",
                "input[type='search']",
                "input[name*='search' i]",
                "input[id*='search' i]",
                "input[aria-label*='search' i]"
            ]
            
            for selector in selectors:
                try:
                    search_input = self.driver.find_element(By.CSS_SELECTOR, selector)
                    if search_input.is_displayed():
                        break
                except NoSuchElementException:
                    continue
            
            if not search_input:
                self.logger.error("❌ Could not find search input")
                return False
            
            # Clear and enter search term
            search_input.clear()
            self.random_delay(1, 2)
            search_input.send_keys(search_term)
            self.random_delay(1, 2)
            
            # Find and click search button
            search_button = None
            button_selectors = [
                "button[type='submit']",
                "button[aria-label*='search' i]",
                "button:contains('Search')",
                ".search-button",
                ".btn-primary"
            ]
            
            for selector in button_selectors:
                try:
                    if "contains" in selector:
                        search_button = self.driver.find_element(By.XPATH, "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'search')]")
                    else:
                        search_button = self.driver.find_element(By.CSS_SELECTOR, selector)
                    
                    if search_button.is_enabled():
                        search_button.click()
                        self.random_delay(5, 10)  # Wait for results
                        return True
                except NoSuchElementException:
                    continue
            
            self.logger.error("❌ Could not find search button")
            return False
            
        except Exception as e:
            self.logger.error(f"❌ Search failed for '{search_term}': {e}")
            return False
    
    def get_search_results(self):
        """Extract all business links from search results"""
        try:
            # Wait for results to appear
            self.wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "table, tbody, .table, .results")))
            self.random_delay(2, 4)
            
            # Find all business links
            business_links = []
            link_selectors = [
                "a[href*='business']",
                "tbody a",
                "table a",
                ".business-name a",
                ".result-item a",
                "[class*='business'] a",
                "[class*='entity'] a"
            ]
            
            for selector in link_selectors:
                try:
                    links = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    for link in links:
                        if link.text.strip() and link.is_displayed():
                            href = link.get_attribute('href')
                            if href and ('business' in href or 'entity' in href):
                                business_links.append(link)
                except NoSuchElementException:
                    continue
            
            # Remove duplicates by href
            unique_links = []
            seen_hrefs = set()
            for link in business_links:
                href = link.get_attribute('href')
                if href and href not in seen_hrefs:
                    seen_hrefs.add(href)
                    unique_links.append(link)
            
            self.logger.info(f"📊 Found {len(unique_links)} unique business results")
            return unique_links
            
        except TimeoutException:
            self.logger.warning("⏰ No search results found within timeout period")
            return []
        except Exception as e:
            self.logger.error(f"❌ Error getting search results: {e}")
            return []
    
    def extract_business_details(self):
        """Extract business details in the exact JSON format specified"""
        business_data = {
            "entity_id": "",
            "business_name": "",
            "entity_type": "",
            "status": "",
            "ar_standing": "",
            "ar_due_date": "",
            "initial_filing_date": "",
            "resident_agent": "",
            "registered_office_address": "",
            "management_type": ""
        }
        
        try:
            # Wait for details to load
            self.wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))
            self.random_delay(3, 6)
            
            # Get all text content
            page_text = self.driver.page_source
            visible_text = self.driver.find_element(By.TAG_NAME, "body").text
            
            # More sophisticated extraction based on common patterns
            lines = [line.strip() for line in visible_text.split('\n') if line.strip()]
            
            # Look for specific patterns in the text
            for i, line in enumerate(lines):
                line_lower = line.lower()
                
                # Entity ID / File Number
                if not business_data["entity_id"]:
                    if any(term in line_lower for term in ['file number', 'entity id', 'entity number', 'id:']):
                        if i + 1 < len(lines) and lines[i + 1].strip():
                            business_data["entity_id"] = lines[i + 1].strip()
                        else:
                            # Try to extract from current line
                            parts = line.split(':')
                            if len(parts) > 1:
                                business_data["entity_id"] = parts[1].strip()
                
                # Business Name
                if not business_data["business_name"]:
                    if any(term in line_lower for term in ['business name', 'company name', 'entity name']):
                        if i + 1 < len(lines) and lines[i + 1].strip():
                            business_data["business_name"] = lines[i + 1].strip().upper()
                
                # Entity Type
                if not business_data["entity_type"]:
                    if any(term in line_lower for term in ['entity type', 'business type', 'type:']):
                        if i + 1 < len(lines) and lines[i + 1].strip():
                            business_data["entity_type"] = lines[i + 1].strip()
                
                # Status
                if not business_data["status"]:
                    if any(term in line_lower for term in ['status:', 'current status']):
                        if i + 1 < len(lines) and lines[i + 1].strip():
                            business_data["status"] = lines[i + 1].strip()
                        else:
                            # Check for active/inactive in the line
                            if 'active' in line_lower:
                                business_data["status"] = "Active"
                            elif 'inactive' in line_lower or 'dissolved' in line_lower:
                                business_data["status"] = "Inactive"
                
                # AR Standing
                if not business_data["ar_standing"]:
                    if any(term in line_lower for term in ['ar standing', 'annual report standing']):
                        if i + 1 < len(lines) and lines[i + 1].strip():
                            business_data["ar_standing"] = lines[i + 1].strip()
                
                # AR Due Date
                if not business_data["ar_due_date"]:
                    if any(term in line_lower for term in ['ar due date', 'annual report due']):
                        if i + 1 < len(lines) and lines[i + 1].strip():
                            business_data["ar_due_date"] = lines[i + 1].strip()
                
                # Initial Filing Date
                if not business_data["initial_filing_date"]:
                    if any(term in line_lower for term in ['initial filing date', 'filing date', 'date filed']):
                        if i + 1 < len(lines) and lines[i + 1].strip():
                            business_data["initial_filing_date"] = lines[i + 1].strip()
                
                # Resident Agent
                if not business_data["resident_agent"]:
                    if any(term in line_lower for term in ['resident agent', 'registered agent']):
                        if i + 1 < len(lines) and lines[i + 1].strip():
                            business_data["resident_agent"] = lines[i + 1].strip().upper()
                
                # Registered Office Address (may span multiple lines)
                if not business_data["registered_office_address"]:
                    if any(term in line_lower for term in ['registered office', 'business address', 'principal office']):
                        address_lines = []
                        for j in range(i + 1, min(i + 6, len(lines))):
                            next_line = lines[j].strip()
                            if next_line and not any(x in next_line.lower() for x in 
                                                   ['management', 'filing', 'history', 'agent', 'email', 'phone']):
                                address_lines.append(next_line)
                            else:
                                break
                        if address_lines:
                            business_data["registered_office_address"] = ', '.join(address_lines).upper()
                
                # Management Type
                if not business_data["management_type"]:
                    if any(term in line_lower for term in ['management type', 'managed by']):
                        if i + 1 < len(lines) and lines[i + 1].strip():
                            business_data["management_type"] = lines[i + 1].strip()
            
            # Fallback: Try to find business name in page title or headers
            if not business_data["business_name"]:
                try:
                    title = self.driver.title
                    if title and "michigan" not in title.lower():
                        business_data["business_name"] = title.upper()
                except:
                    pass
            
            self.logger.info(f"✅ Extracted details for: {business_data['business_name'] or 'Unknown'}")
            return business_data
            
        except Exception as e:
            self.logger.error(f"❌ Error extracting business details: {e}")
            return business_data
    
    def extract_filing_history(self):
        """Extract filing history data"""
        filing_history = []
        
        try:
            # Try to find and click history/filings button
            history_buttons = [
                "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'history')]",
                "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'filing')]",
                "//a[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'history')]",
                "//a[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'filing')]"
            ]
            
            for xpath in history_buttons:
                try:
                    button = self.driver.find_element(By.XPATH, xpath)
                    if button.is_displayed() and button.is_enabled():
                        self.logger.info("📋 Clicking history/filings button")
                        button.click()
                        self.random_delay(4, 8)
                        break
                except NoSuchElementException:
                    continue
            
            # Extract filing history from tables
            try:
                tables = self.driver.find_elements(By.TAG_NAME, "table")
                for table in tables:
                    rows = table.find_elements(By.TAG_NAME, "tr")
                    
                    for row in rows[1:]:  # Skip header row
                        try:
                            cells = row.find_elements(By.TAG_NAME, "td")
                            if len(cells) >= 2:
                                filing = {
                                    "document": cells[0].text.strip() if len(cells) > 0 else "",
                                    "filed_date": cells[1].text.strip() if len(cells) > 1 else "",
                                    "status": cells[2].text.strip() if len(cells) > 2 else "Accepted"
                                }
                                
                                # Only add if we have meaningful data
                                if filing["document"] and filing["filed_date"]:
                                    filing_history.append(filing)
                        except Exception as e:
                            continue
                            
            except Exception as e:
                self.logger.warning(f"📝 No table data found for filing history: {e}")
            
            self.logger.info(f"📋 Found {len(filing_history)} filing records")
            
        except Exception as e:
            self.logger.error(f"❌ Error extracting filing history: {e}")
        
        return filing_history
    
    def process_business(self, business_link, search_term):
        """Process a single business listing"""
        try:
            business_name = business_link.text.strip()[:50]  # Truncate for logging
            self.logger.info(f"🏢 Processing: {business_name}")
            
            business_link.click()
            self.random_delay(5, 10)
            
            # Extract business details
            business_data = self.extract_business_details()
            
            # Extract filing history
            filing_history = self.extract_filing_history()
            
            # Create final JSON object in exact specified format
            final_data = {
                "entity_id": business_data["entity_id"],
                "business_name": business_data["business_name"],
                "entity_type": business_data["entity_type"],
                "status": business_data["status"],
                "ar_standing": business_data["ar_standing"],
                "ar_due_date": business_data["ar_due_date"],
                "initial_filing_date": business_data["initial_filing_date"],
                "resident_agent": business_data["resident_agent"],
                "registered_office_address": business_data["registered_office_address"],
                "management_type": business_data["management_type"],
                "filing_history": filing_history
            }
            
            # Only save if we have at least a business name or entity ID
            if final_data["business_name"] or final_data["entity_id"]:
                self.all_businesses.append(final_data)
                self.logger.info(f"💾 Saved data for: {final_data['business_name']}")
                
                # Save incremental backup
                self.save_backup()
            else:
                self.logger.warning("⚠️  Skipping business - no identifiable data found")
            
            # Go back to search results
            self.driver.back()
            self.random_delay(4, 7)
            
            return True
            
        except Exception as e:
            self.logger.error(f"❌ Error processing business: {e}")
            # Try to go back to search results
            try:
                self.driver.back()
                self.random_delay(3, 5)
            except:
                pass
            return False
    
    def generate_search_terms(self):
        """Generate A-Z and AA-ZZ search terms"""
        search_terms = []
        
        # Single letters A-Z
        search_terms.extend(list(string.ascii_uppercase))
        
        # Two-letter combinations AA-ZZ
        for first_letter in string.ascii_uppercase:
            for second_letter in string.ascii_uppercase:
                search_terms.append(first_letter + second_letter)
        
        self.logger.info(f"🔤 Generated {len(search_terms)} search terms")
        return search_terms
    
    def crawl_all_businesses(self, max_searches=None):
        """Main method to crawl all businesses using A-Z combinations"""
        self.logger.info("🎯 Starting comprehensive A-Z business crawl...")
        
        if not self.navigate_to_search_page():
            self.logger.error("❌ Failed to initialize crawler")
            return
        
        search_terms = self.generate_search_terms()
        
        if max_searches:
            search_terms = search_terms[:max_searches]
            self.logger.info(f"🔧 Limiting to first {max_searches} search terms for testing")
        
        total_businesses = 0
        
        for i, search_term in enumerate(search_terms, 1):
            self.logger.info(f"📖 Progress: {i}/{len(search_terms)} - Current term: '{search_term}'")
            
            try:
                if self.perform_search(search_term):
                    business_links = self.get_search_results()
                    
                    if business_links:
                        self.logger.info(f"🏢 Processing {len(business_links)} businesses for '{search_term}'")
                        
                        # Process each business in the results
                        for j, business_link in enumerate(business_links, 1):
                            self.logger.info(f"   [{j}/{len(business_links)}] Processing business...")
                            if self.process_business(business_link, search_term):
                                total_businesses += 1
                            
                            # Take a break every 10 businesses
                            if j % 10 == 0:
                                self.logger.info("💤 Taking a longer break...")
                                self.random_delay(10, 15)
                    
                    else:
                        self.logger.info(f"❌ No results found for '{search_term}'")
                
                # Save progress after each search term
                self.save_final_output()
                
                # Strategic delay between search terms
                if i % 5 == 0:
                    self.logger.info("⏳ Extended delay between search terms...")
                    self.random_delay(15, 25)
                else:
                    self.random_delay(8, 15)
                    
            except Exception as e:
                self.logger.error(f"💥 Critical error processing search term '{search_term}': {e}")
                # Try to recover by reloading the search page
                try:
                    self.navigate_to_search_page()
                except:
                    pass
                continue
        
        self.logger.info(f"🎉 Crawling completed! Total businesses processed: {total_businesses}")
    
    def save_backup(self):
        """Save incremental backup"""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"backup_michigan_businesses_{timestamp}.json"
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(self.all_businesses, f, indent=2, ensure_ascii=False)
        except Exception as e:
            self.logger.error(f"❌ Error saving backup: {e}")
    
    def save_final_output(self):
        """Save final JSON output"""
        try:
            filename = "michigan_businesses_complete.json"
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(self.all_businesses, f, indent=2, ensure_ascii=False)
            self.logger.info(f"💾 Data saved to {filename} - Total records: {len(self.all_businesses)}")
        except Exception as e:
            self.logger.error(f"❌ Error saving final output: {e}")
    
    def cleanup(self):
        """Clean up resources"""
        if hasattr(self, 'driver') and self.driver:
            self.driver.quit()
            self.logger.info("🔚 Browser closed")

def main():
    """Main execution function"""
    crawler = None
    try:
        print("🚀 Michigan Business Crawler Starting...")
        print("=" * 50)
        
        # Initialize crawler (set headless=True for production)
        crawler = MichiganBusinessCrawler(headless=False)
        
        # Start comprehensive crawl
        # For testing, you can limit the number of search terms
        crawler.crawl_all_businesses(max_searches=None)  # Set to None for complete A-Z
        
        print("=" * 50)
        print(f"✅ Crawling completed successfully!")
        print(f"📊 Total businesses collected: {len(crawler.all_businesses)}")
        print(f"💾 Data saved to: michigan_businesses_complete.json")
        
    except KeyboardInterrupt:
        print("\n⏹️  Crawling interrupted by user")
        if crawler and crawler.all_businesses:
            crawler.save_final_output()
            print(f"💾 Saved {len(crawler.all_businesses)} businesses before exit")
    except Exception as e:
        print(f"💥 Fatal error: {e}")
    finally:
        if crawler:
            crawler.cleanup()

if __name__ == "__main__":
    main()
    