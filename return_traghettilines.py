from decimal import Decimal
import pandas as pd
import pymysql
import json
import os
from parsel import Selector
from selenium.webdriver.support.select import Select
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import NoSuchElementException
import re
# from rapidfuzz import fuzz
from datetime import datetime
import time
from fuzzywuzzy import fuzz
# import undetected_chromedriver as uc

def match_operator(input_name, title, fuzzy_threshold=80):
    stopwords = {"del", "di", "de", "la", "le", "of", "the", "da", "do"}

    # Normalize strings
    input_clean = re.sub(r'[^a-z0-9 ]', '', input_name.lower())
    title_clean = re.sub(r'[^a-z0-9 ]', '', title.lower())

    # Direct full or partial match
    if input_clean in title_clean or title_clean in input_clean:
        return True

    # Token overlap (using sets here is fine)
    input_tokens_set = set(input_clean.split())
    title_tokens_set = set(title_clean.split())
    common_tokens = input_tokens_set & title_tokens_set
    if len(common_tokens) >= max(1, min(len(input_tokens_set), len(title_tokens_set)) // 2):
        return True

    # Abbreviation match (preserve order for abbrev)
    title_tokens_list = title_clean.split()
    abbrev = ''.join(word[0] for word in title_tokens_list if word not in stopwords)
    if input_clean == abbrev.lower():
        return True

    # Reverse abbreviation check
    input_tokens_list = input_clean.split()
    input_abbrev = ''.join(word[0] for word in input_tokens_list if word not in stopwords)
    if input_abbrev == title_clean.replace(" ", ""):
        return True

    # Fuzzy match
    if fuzz.ratio(input_clean, title_clean) >= fuzzy_threshold:
        return True

    return False


class InputScraper:
    def __init__(self, all_input=[]):
        self.all_inputs = all_input
        self.output = []

    def save_item_db(self, item=None):
        cols = "`, `".join(item.keys())
        cols = f"`{cols}`"
        placeholders = ", ".join(["%s"] * len(item))
        values = tuple(item.values())
        query = f"INSERT INTO uk_data ({cols}) VALUES ({placeholders})"
        cur.execute(query, values)
        con.commit()
        cur.execute('update uk_input_data set status="Done" where id=%s', (item['id']))
        con.commit()
        print("✅️ Inserted", item['id'])

    def get_price(self, raw_data=None):
        def clean_price(price_str):
            if not price_str:
                return None
            price_str = (
                price_str.replace("\xa0", "")
                .replace(",", ".")
                .replace("€", "")
                .replace("£", "")
                .strip()
            )
            try:
                # Use Decimal to preserve formatting
                decimal_value = Decimal(price_str)
                return decimal_value.quantize(Decimal("0.00"))  # keep 2 decimal places
            except Exception:
                return None

        # Use raw_data directly if it's already a Selector, else create one
        selector = raw_data if isinstance(raw_data, Selector) else Selector(text=raw_data)

        first_price = selector.xpath(
            "//span[@id='ContentPlaceHolder_Header_HeadingBread_Stp_Riepilogo_Label_PrezzoAndata']/text()"
        ).get()

        return_price = selector.xpath(
            "//span[@id='ContentPlaceHolder_Header_HeadingBread_Stp_Riepilogo_Label_PrezzoRitorno']/text()"
        ).get()

        fee = selector.xpath(
            "//span[@id='ContentPlaceHolder_Header_HeadingBread_Stp_Riepilogo_Label_PrezzoDirittiDiPrenotazione']/text()"
        ).get()

        total_price = selector.xpath(
            "//span[@id='ContentPlaceHolder_Header_HeadingBread_Stp_Riepilogo_Label_PrezzoTotale']/text()"
        ).get()

        # Clean numeric values
        first_price_val = clean_price(first_price) or 0
        return_price_val = clean_price(return_price) or 0
        fee_val = clean_price(fee) or 0
        total_price_val = clean_price(total_price) or 0

        # Sum outward + return
        outward_total = first_price_val + return_price_val

        return {
            "outward_price": outward_total,
            "booking_fee": fee_val,
            "total_price": total_price_val,
        }

    def save_the_page(self, response=None, id=None, final_price=False):
        """
        Usecase: To save the result into html page.
        """
        if not final_price:
            file_loc = r"D:\\Prutha\\Projects\\Ferry\\return_Pagesave\\"
            os.makedirs(file_loc, exist_ok=True)
        else:
            file_loc = r"D:\\Prutha\\Projects\\Ferry\\return_price_pagesave\\"
            os.makedirs(file_loc, exist_ok=True)
        file_name = f'{file_loc}{id}.html'
        if not os.path.exists(file_name):
            with open(file_name, 'w', encoding='utf-8') as f:
                f.write(response)
        return None

    def extract_exact_result(self, driver=None, row=None):
        response = driver.page_source
        self.save_the_page(response=response, id=row['id'])
        print("page saved--------------")

        current_date = datetime.now().date()
        if row['input_date'].date() < current_date:
            return None

        else:
            input_params = json.loads(row['input_params'])
            response = Selector(text=response)
            time.sleep(5)
            all_data_outward = response.xpath("//div[@class='partenze-container-a']/div[contains(@data-partenza-id, '')]")
            ferry_operator_price_list = []
            if all_data_outward:
                for idx,each_div in enumerate(all_data_outward):
                    result_id = each_div.xpath(".//@data-partenza-id").get()
                    if not result_id:
                        continue

                    departure_time = each_div.xpath(".//span[contains(@class, 'ora ')]/text()").get(default="").strip()
                    take_off_time = str(row['input_date'].strftime("%H:%M"))

                    ferry_operator_alt = each_div.xpath(".//div[@class='inbox-compagnia']/div/img/@title").get(
                        default="").strip()

                    if match_operator(row['ferry_operator'], ferry_operator_alt):
                        if departure_time == take_off_time:
                            try:
                                if input_params.get('cabin') and input_params['cabin'] != 0:
                                    cabin_radio_btn = driver.find_element(By.XPATH,
                                                                          "//label/input[@data-tipo-sistemazione='3']/following-sibling::span")
                                    cabin_radio_btn.click()
                                else:

                                    standard_data_radio_btn = driver.find_elements(By.XPATH,
                                                                                  "//label/input[@data-tipo-sistemazione='0']/following-sibling::span")
                                    if len(standard_data_radio_btn) == 1:
                                        standard_data_radio_btn[0].click()
                                    else:
                                        standard_data_radio_btn[idx].click()


                                all_data_return = response.xpath(
                                    "//div[@class='partenze-container-r']/div[contains(@data-partenza-id, '')]")

                                lowest_option = None

                                for idx, each_div in enumerate(all_data_return):
                                    result_id = each_div.xpath(".//@data-partenza-id").get()
                                    if not result_id:
                                        continue

                                    ferry_operator_alt = each_div.xpath(
                                        ".//div[@class='inbox-compagnia']/div/img/@title").get(
                                        default="").strip()

                                    if match_operator(row['ferry_operator'], ferry_operator_alt):
                                        try:
                                            # Selenium: locate price span for this result_id
                                            price_el = driver.find_element(
                                                By.XPATH,
                                                f"(//div[@class='partenze-container-r']/div[contains(@data-partenza-id, '{result_id}')]//span[contains(@class, 'upriezz')])[1]"
                                            )
                                            # Extract and normalize price text
                                            price_text = price_el.text.strip().replace("£", "").replace(" ",
                                                                                                        "").replace(",",
                                                                                                                    ".")
                                            print("price_text::::",price_text)
                                            if price_text == 'n.a.':
                                                continue
                                            else:
                                                price_value = float(price_text)

                                                if lowest_option is None or price_value < lowest_option["price"]:
                                                    lowest_option = {
                                                        "result_id": result_id,
                                                        "price": price_value
                                                    }


                                        except NoSuchElementException:
                                            print(f"❌ Price not found for {result_id}")

                                # Click the radio button for the lowest price match
                                if lowest_option:
                                    try:
                                        dict_dict = {}
                                        try:
                                            radio_btn = driver.find_element(
                                                By.XPATH,
                                                f"//div[@class='box-risultato box-shape8 no-sistemazioni r' and @data-partenza-id='{lowest_option['result_id']}']//input[@type='radio' and @data-tipo-sistemazione='0']/following-sibling::span"
                                            )
                                            driver.execute_script("arguments[0].click();", radio_btn)
                                        except:
                                            radio_btn = driver.find_element(
                                                By.XPATH,
                                                f"//div[@class='box-risultato box-shape8 si-sistemazioni r' and @data-partenza-id='{lowest_option['result_id']}']//input[@type='radio' and @data-tipo-sistemazione='0']/following-sibling::span"
                                            )
                                            driver.execute_script("arguments[0].click();", radio_btn)

                                        print(f"✅ Clicked lowest price: £{lowest_option['price']}")
                                        book_now_btn = driver.find_element(By.XPATH,
                                                                           "//a[@id='ContentPlaceHolder1_LinkButton_Prenota']")
                                        book_now_btn.click()
                                        time.sleep(5)

                                        self.save_the_page(id=row['id'], response=driver.page_source, final_price=True)
                                        standard_raw_data = driver.find_element(By.XPATH,
                                                                                "//div[@class='row table-title'][h2[contains(text(), 'Prices summary')]]/following-sibling::div")
                                        raw_html = standard_raw_data.get_attribute('outerHTML')

                                        dict_dict['price'] = self.get_price(raw_data=raw_html)
                                        print("price::::::", dict_dict['price'])
                                        ferry_operator_price_list.append(dict_dict['price'])
                                    except NoSuchElementException:
                                        print(f"❌ Radio button not found for result_id {lowest_option['result_id']}")

                            except NoSuchElementException:
                                cur.execute("UPDATE uk_input_data SET status='N/A cabin' WHERE id=%s", (row['id'],))
                                con.commit()
                                print(f"❌ No cabin element found")
                                continue

                        else:
                            print(f"no time matched")
                            cur.execute("update uk_input_data set status='N/A' where id=%s", (row['id']))
                            con.commit()
                    else:
                        print(f"No match for {row['ferry_operator']} ↔ {ferry_operator_alt}")
                        continue


            if ferry_operator_price_list:
                return ferry_operator_price_list[0]
            else:
                return None

    def extract_cabin(self, page_sourc=None, row=None):
        row = json.loads(row['input_params'])
        total_passenger = row['persons']
        list_cabins = []
        response2 = Selector(page_sourc)
        cabins_data = response2.xpath(
            "//div[contains(@class, 'cabine-disponibili')]//div[contains(@class, 'radio-container')]")
        for cabin in cabins_data:
            price = cabin.xpath(".//span[@data-price-in-cents]/@data-price-in-cents").get()
            persons = cabin.xpath(
                ".//div[contains(@class, 'informazione')]//div[contains(text(), 'Letti')]/text()").get()
            if price and persons:
                persons = int(persons.replace("Letti", '').strip())
                if persons == total_passenger:
                    selection_id = cabin.xpath(".//@data-index").get()
                    list_cabins.append({'price': price, 'selection_id': selection_id})
        if list_cabins:
            list_cabins = sorted(list_cabins, key=lambda x: x['price'])
            return list_cabins[0]
        else:
            return None

    def run(self, row):
        """
        Usecase: Recieve input and submit the form using input details and extract some details as per clinet requirement.
        """
        print("row:::",row)
        location_org = row['route']
        raw_date_input = str(row['input_date'].date().strftime("%a %d %b %Y"))
        raw_return_date_input = str(row['second_date'].date().strftime("%a %d %b %Y"))
        location = location_org.split("-")[0].capitalize()
        return_location = location_org.split("-")[-1].capitalize()
        location_clean = re.sub(r"\s*\([^)]*\)", "", location_org).strip()

        origin, destination = [part.strip().lower() for part in location_clean.split("-")]
        origin = re.sub(r'\bnice\b', 'nizza', origin, flags=re.IGNORECASE)
        destination = re.sub(r'\bnice\b', 'nizza', destination, flags=re.IGNORECASE)
        print(f" origin ::: {origin}---------> destination ::: {destination}")
        input_params = json.loads(row['input_params'])
        url = 'https://www.misterferry.co.uk/'
        options = webdriver.ChromeOptions()
        # options.add_argument("--incognito")
        options.add_argument("--log-level=1")
        options.add_argument("--start-maximized")
        prefs = {'profile.default_content_setting_values': {'css': 2}}
        options.add_experimental_option('prefs', prefs)
        driver = webdriver.Chrome(options=options)
        # driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
        try:
            driver.get(url)
            WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//button[text()='I accept']"))
            )
            cookie_ele = driver.find_element(By.XPATH, "//button[text()='I accept']")
            if cookie_ele:
                cookie_ele.click()
            if input_params['return_bool']:
                roundtrip_button = driver.find_element(By.XPATH, "//label[@for='input_AR']")
                roundtrip_button.click()
                print("clicked--------------")

            # wait = WebDriverWait(driver, 10)
            # depart_input = wait.until(EC.element_to_be_clickable((By.ID, "tratte_lista")))
            # depart_input.clear()
            # depart_input.click()
            # depart_input.send_keys(location)
            # time.sleep(3)
            # sugestion_response = Selector(driver.page_source)
            # suggestion_id = None
            # time.sleep(2)
            # all_suggestion = sugestion_response.xpath("//ul[contains(@id, 'andata')]//li")
            #
            # if all_suggestion:
            #     for loc in all_suggestion:
            #         arrival_city = "".join(loc.xpath(".//span[@class='porto-arrivo']//text()").getall()).strip()
            #         threshold = 80
            #         if fuzz.partial_ratio(arrival_city.lower(), return_location.lower()) > threshold:
            #             suggestion_id = loc.xpath(".//@id").get() or loc.xpath(".//@data-trattaid").get()
            #             print(f"✅ Match found: Arrival = {arrival_city}, ID = {suggestion_id}")
            #             break
            #
            #
            #     if not suggestion_id:
            #         for loc in all_suggestion:
            #             name_loc = loc.xpath(".//span[@class='port']/text()").get(default="").strip()
            #             if name_loc:
            #                 words = name_loc.split()
            #                 if any(word.lower().startswith(return_location[:2].lower()) for word in words):
            #                     suggestion_id = loc.xpath(".//@id").get() or loc.xpath(".//@data-trattaid").get()
            #                     print(f"🔁 Fallback match: Port = {name_loc}, ID = {suggestion_id}")
            #                     break
            #
            # if not suggestion_id:
            #     cur.execute("update uk_input_data set status='N/A Location' where id=%s", (row['id'],))
            #     con.commit()
            #     print("❌ No Location Found.")
            #     return None
            # wait = WebDriverWait(driver, 10)
            # try:
            #     suggestion_xpath = f'//li[contains(@class, "ui-menu-item") and @data-trattaid={suggestion_id}]'
            #     suggestion = wait.until(EC.presence_of_element_located((By.XPATH, suggestion_xpath)))
            #     driver.execute_script("arguments[0].scrollIntoView(true);", suggestion)
            #     time.sleep(0.5)
            #     wait.until(EC.element_to_be_clickable((By.XPATH, suggestion_xpath))).click()
            # except Exception as e:
            #     print(f"Error clicking suggestion: {e}")
            #
            # return_location = location_org.split("-")[-1].capitalize()
            # print("return_location:::::",return_location)
            # location = location_org.split("-")[0].capitalize()
            # return_input = wait.until(EC.element_to_be_clickable((By.ID, "tratte_lista_rit")))
            # return_input.clear()
            # return_input.click()
            # return_input.send_keys(return_location)
            #
            # try:
            #     # Wait for the suggestion list and click the first item
            #     first_suggestion_xpath = "(//ul[contains(@id, 'ritorno')]//li)[1]"
            #     first_suggestion = wait.until(EC.element_to_be_clickable((By.XPATH, first_suggestion_xpath)))
            #     driver.execute_script("arguments[0].scrollIntoView(true);", first_suggestion)
            #     time.sleep(1)
            #     first_suggestion.click()
            #     print("✅ Clicked first return suggestion")
            #
            # except Exception as e:
            #     print(f"❌ No suggestions found for {return_location}: {e}")
            #     cur.execute("update uk_input_data set status='N/A Location' where id=%s", (row['id'],))
            #     con.commit()
            #     return None
            time.sleep(20)
            # driver.execute_script(f"document.getElementById('arrival').value = '{raw_date_input}';")
            # time.sleep(0.5)
            # driver.execute_script(f"document.getElementById('departure').value = '{raw_return_date_input}';")
            # time.sleep(0.5)
            driver.execute_script(f"""
                document.getElementById('arrival').value = '{raw_date_input}';
                document.getElementById('departure').value = '{raw_return_date_input}';
                var event = new Event('change', {{ bubbles: true }});
                document.getElementById('arrival').dispatchEvent(event);
                document.getElementById('departure').dispatchEvent(event);
            """)

            # open the passenger box
            WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//input[@id='input_NumeroPaxAndata']")))
            open_passenger_box = driver.find_element(By.XPATH, "//input[@id='input_NumeroPaxAndata']")
            open_passenger_box.click()
            print("open_passenger_box clicked")


            # passenger_select=driver.find_element(By.XPATH,"//select[@id='select_NumeroPasseggeriAndata']")
            # passenger_select.click()

            # filling passenger number
            # possible_plus_xpaths = [
            #     "//input[@id='departure-passengers-type1']/following-sibling::input[@type='button' and @value='+']",
            #     "//input[contains(@id, 'departure-adults-type0')]/following-sibling::input[contains(@value, '+')]",
            #     "//input[contains(@id, 'departure-adults-type2')]/ancestor::div[1]//input[contains(@type, 'button') and contains(@value, '+')]"
            # ]
            #
            # input_pass = None
            # wait = WebDriverWait(driver, 5)
            # for xpath in possible_plus_xpaths:
            #     try:
            #         input_pass = wait.until(EC.element_to_be_clickable((By.XPATH, xpath)))
            #         if input_pass:
            #             for _ in range(input_params['persons']):
            #                 try:
            #                     input_pass.click()
            #                     time.sleep(0.5)
            #                 except ElementClickInterceptedException:
            #                     break
            #             break
            #     except TimeoutException:
            #         pass
            # try:
            #     for age in range(1, input_params['persons'] + 1):
            #         age_xpath = f"//input[contains(@name, 'DepartPassengers.PassengersAges') and contains(@placeholder, 'Età {age}')]"
            #         pass_age = driver.find_element(By.XPATH, age_xpath)
            #         if pass_age:
            #             pass_age.click()
            #             pass_age.send_keys('40')
            #             time.sleep(0.5)
            # except NoSuchElementException:
            #     pass

            # try:
            #     WebDriverWait(driver, 10).until(
            #         EC.element_to_be_clickable((By.XPATH, "//select[@id='select_NumeroAdultiTipo2Andata']")))
            # except:
            #     WebDriverWait(driver, 10).until(
            #         EC.element_to_be_clickable((By.XPATH, "//select[@id='select_NumeroPasseggeriAndata']")))
            possible_ids = [
                "select_NumeroAdultiTipo2Andata",
                "select_NumeroPasseggeriAndata",
                "select_AdultiAndata"
            ]

            element = None

            for pid in possible_ids:
                try:
                    element = WebDriverWait(driver, 5).until(
                        EC.visibility_of_element_located((By.ID, pid))
                    )
                    if element.is_enabled():
                        break
                except:
                    continue

            if not element:
                raise Exception("No interactable passenger select element found.")

            # Create Select object
            passenger_select = Select(element)

            # passenger_select = Select(driver.find_element(By.ID, "select_NumeroAdultiTipo2Andata"))
            num_passengers = input_params['persons']

            if num_passengers <= 9:
                passenger_select.select_by_value(str(num_passengers))
            else:
                passenger_select.select_by_value("10")  # Value for 'More than 9 (group)'

            try:
                for age in range(0, input_params['persons']):
                    age_xpath = f"//input[contains(@id, 'eta_{age}_Andata')]"
                    pass_age = driver.find_element(By.XPATH, age_xpath)
                    if pass_age:
                        pass_age.click()
                        pass_age.send_keys('40')
                        time.sleep(0.5)
            except NoSuchElementException:
                pass

            driver.execute_script("window.scrollTo(0, 300);")
            confirm_btn = WebDriverWait(driver, 10).until(
                EC.any_of(
                    EC.element_to_be_clickable((By.XPATH, "//button[text()='CONFIRM']")),
                    EC.element_to_be_clickable((By.XPATH, "//button[text()='CONTINUE']"))
                )
            )
            confirm_btn.click()
            # submit_passe = driver.find_element(By.XPATH, "//button[text()='CONFIRM']")
            # if submit_passe:
            #     submit_passe.click()
            #     time.sleep(0.5)
            time.sleep(0.5)
            try:
                if input_params['car'] and input_params['car'] != 0:
                    driver.execute_script("window.scrollTo(0, 0);")
                    vehicle_xpath = "//input[@id='input_VeicoliAndata']"
                    ele_vehicle = driver.find_element(By.XPATH, vehicle_xpath)
                    if ele_vehicle:
                        ele_vehicle.click()
                    time.sleep(0.5)

                    car_op = driver.find_element(By.XPATH, "//select[@id='select_TipologiaVeicoloAndata']")
                    if car_op:
                        select_car = driver.find_element(By.XPATH,
                                                         "//div[@class='radio-tipologia-veicolo lbabsveicolo']/label[text()='Car']")
                        time.sleep(0.5)
                        select_car.click()
                        time.sleep(0.5)


                    if 'small car' in row['original_input']:
                        print("small car----------")
                        input_car = driver.find_element(By.XPATH, "//input[@id='input_ModelliAutocompleteAndata']")
                        if input_car:
                            input_car.click()
                            input_car.clear()
                            input_car.send_keys("Dacia Spr")
                            time.sleep(1)

                            car_option = WebDriverWait(driver, 10).until(
                                EC.visibility_of_element_located((By.XPATH, "//li[@data-f='0']"))
                            )

                            # driver.execute_script("arguments[0].scrollIntoView(true);", car_option)

                            try:
                                car_option.click()
                            except Exception:
                                # fallback to JS click if normal click fails
                                driver.execute_script("arguments[0].click();", car_option)

                        # # fill the length.
                        # lenght_car = driver.find_element(By.XPATH, "//input[@id='inputLunghezza']")
                        # lenght_car.clear()
                        # lenght_car.send_keys('373')  # static input
                        # time.sleep(0.5)
                        # # fill the height.
                        # height_car = driver.find_element(By.XPATH, "//input[@id='inputAltezza']")
                        # height_car.clear()
                        # height_car.send_keys('151')  # static input.
                        time.sleep(0.5)
                    else:
                        input_car = driver.find_element(By.XPATH, "//input[@id='input_ModelliAutocompleteAndata']")
                        if input_car:
                            input_car.click()
                            input_car.clear()
                            input_car.send_keys("Dacia")
                            time.sleep(1)
                            car_option = WebDriverWait(driver, 10).until(
                                EC.visibility_of_element_located((By.XPATH, "//li[@data-f='0']"))
                            )

                            # driver.execute_script("arguments[0].scrollIntoView(true);", car_option)

                            try:
                                car_option.click()
                            except Exception:
                                # fallback to JS click if normal click fails
                                driver.execute_script("arguments[0].click();", car_option)

                    WebDriverWait(driver, 10).until(
                        EC.element_to_be_clickable((By.XPATH, "//button[contains(@onclick, 'ImpostaVeicoli')]"))
                    )
                    submit_passe = driver.find_element(By.XPATH, "//button[contains(@onclick, 'ImpostaVeicoli')]")
                    if submit_passe:
                        submit_passe.click()
                else:
                    elements = driver.find_elements(By.XPATH, "//input[@id='input_BicicletteAndata']")

                    if elements and elements[0].is_displayed():
                        pass
                    else:
                        try:
                            WebDriverWait(driver, 10).until(
                                EC.element_to_be_clickable(
                                    (By.XPATH,
                                     "//a[@id='ContentPlaceHolder1_bookingmapConfronto_motoreauto_Button_Cerca']"))
                            ).click()
                        except:
                            WebDriverWait(driver, 10).until(
                                EC.element_to_be_clickable(
                                    (By.XPATH, "//input[@id='input_VeicoliAndata']"))
                            ).click()

                        time.sleep(1)
                        no_vehicle_select_xpath = "//input[@name='radio_tipo_veicolo']/following-sibling::label[contains(text(), 'I do not have a vehicle')]"
                        no_vehicle_select = driver.find_element(By.XPATH, no_vehicle_select_xpath)
                        no_vehicle_select.click()
                        time.sleep(1)
                        driver.find_element(By.XPATH,
                                            "//button[contains(normalize-space(text()), 'CONFIRM') and contains(@onclick, 'ImpostaVeicoli')]").click()
                        # search_btn = driver.find_element(By.XPATH,
                        #                                  "//a[@id='ContentPlaceHolder1_bookingmapConfronto_motoreauto_Button_Cerca']")
                        # search_btn.click()
                        time.sleep(3)
                    # WebDriverWait(driver, 30).until(
                    #     EC.visibility_of_element_located((By.XPATH, "//label[contains(normalize-space(), 'not have a vehicle') or contains(normalize-space(), 'no vehicle')]"))
                    #
                # if not input_params['car']:
                #
                    # print("in if not------------")
                    # vehicle_xpath = driver.find_element(By.XPATH,"//div[@class='radio-tipologia-veicolo lbabsveicolo']/label[text()='I do not have a vehicle']")
                    # print("vehicle_xpath::::::::::",vehicle_xpath)
                    # vehicle_xpath.click()
                    # submit_passe = driver.find_element(By.XPATH, "//button[contains(@onclick, 'ImpostaVeicoli')]")
                    # submit_passe.click()
                    # Wait for the element to be present
                    # ele_vehicle = WebDriverWait(driver, 10).until(
                    #     EC.presence_of_element_located((By.XPATH, vehicle_xpath))
                    # )
                    # driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", ele_vehicle)
                    # time.sleep(0.5)
                    #
                    # actions = ActionChains(driver)
                    # actions.move_to_element(ele_vehicle).click().perform()
                    #
                    # time.sleep(1)
                    # driver.execute_script("window.scrollBy(0, 300);")
                    # submit_button_xpath = "//button[@id='confirm-2']"
                    # submit_passe = WebDriverWait(driver, 10).until(
                    #     EC.element_to_be_clickable((By.XPATH, submit_button_xpath)))
                    # # driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", submit_passe)
                    # submit_passe.click()
                    # time.sleep(0.5)
            except Exception as e:
                print(e)

            driver.execute_script("window.scrollTo(0, 300);")
            search_btn = driver.find_element(By.XPATH,"//a[@id='ContentPlaceHolder1_bookingmapConfronto_motoreauto_Button_Cerca']")
            # driver.execute_script("arguments[0].scrollIntoView(true);", search_btn)
            time.sleep(0.5)
            # driver.execute_script("arguments[0].click();", search_btn)
            # search_btn = driver.find_element(By.XPATH, "//button[contains(@onclick, 'ImpostaVeicoli')]")
            search_btn.click()
            # driver.execute_script("arguments[0].click();", search_btn)
            # search_btn = driver.find_element(By.XPATH,
            #                                  "//a[@id='ContentPlaceHolder1_bookingmapConfronto_motoreauto_Button_Cerca']")
            # search_btn.click()
            time.sleep(2)
            # now extract the all results and find perfect one. i am using function to keep code moduler and clean.
            WebDriverWait(driver, 30).until(
                EC.visibility_of_element_located((By.XPATH, '//div[@id="nuova_result"]'))
            )

            # WebDriverWait(driver, 15).until(
            #     EC.visibility_of_element_located((By.XPATH, '//div[@class="partenze-container-a"]'))
            # )
            # Scroll to the bottom of the page
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(5)
            extracted_data = self.extract_exact_result(row=row, driver=driver)

            if extracted_data:
                price_info = extracted_data[0] if isinstance(extracted_data, list) else extracted_data
                row['final_price'] = str(price_info.get('total_price', ''))
                row['first_price'] = str(price_info.get('outward_price', ''))
                # row['return_price'] = str(price_info.get('return_price', ''))
                row['fees'] = str(price_info.get('booking_fee', ''))
                row.pop('status')
                row.pop('second_date')
                self.save_item_db(item=row)

            else:
                print("fail to fetch data or no data found")
                cur.execute("update uk_input_data set status='N/A' where id=%s", (row['id']))
                con.commit()

        except Exception as e:
            if any(term in str(e) for term in ["'n.d.'", "'Esaurito'", "'Esaurito'"]):
                cur.execute("update uk_input_data set status='N/A' where id=%s", (row['id'],))
                con.commit()
                # print("❌ No Matching Data Found.")
            print("Error:", e)
        finally:
            time.sleep(5)  # To visually verify the automation (optional)
            driver.quit()

    def main(self):
        """
        ->Usecase: To process the input and extract perticular details as per client requirement,
        ->use function: it use `run()` function to pass the input.
        """
        if self.all_inputs:
            for raw in self.all_inputs:
                self.run(row=raw)


if __name__ == "__main__":
    SCREEN_SHOT_PATH_CABIN = 'cabin_pagesave'
    excel_df = pd.read_excel(r"returndate.xlsx")
    excel_df['id'] = excel_df['id'].astype(int)
    con = pymysql.connect(user='root', host='localhost', password='actowiz', database='traghettilines')
    cur = con.cursor(pymysql.cursors.DictCursor)
    cur.execute("SELECT * FROM traghettilines.`uk_input_data`  WHERE original_input LIKE '%return trip' AND input_date > NOW() and status='N/A';")
    # cur.execute("SELECT * FROM uk_input_data WHERE id=13")
    # cur.execute("SELECT * FROM uk_input_data WHERE status='yet' limit 1")
    db_rows = cur.fetchall()
    result = []
    for row in db_rows:
        row_id = int(row['id'])
        match = excel_df[excel_df['id'] == row_id]
        if not match.empty and pd.notnull(match.iloc[0]['second_date']):
            sec_date = match.iloc[0]['second_date']
            if hasattr(sec_date, 'to_pydatetime'):
                row['second_date'] = sec_date.to_pydatetime()
            else:
                row['second_date'] = datetime.combine(sec_date, time.min)
        result.append(row)
    scraped_obj = InputScraper(all_input=result)
    scraped_obj.main()

