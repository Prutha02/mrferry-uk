import re
from logging import exception

from selenium.webdriver.common.action_chains import ActionChains
import pandas as pd
from decimal import Decimal
import pymysql
import time
import json
import os
from parsel import Selector
from selenium.webdriver.support.select import Select
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from datetime import datetime, timedelta
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import NoSuchElementException
from selenium.common.exceptions import TimeoutException, ElementClickInterceptedException
import re
from rapidfuzz import fuzz

# def match_operator(input_name, title, fuzzy_threshold=60):
#     # Normalize strings
#     input_clean = re.sub(r'[^a-z0-9 ]', '', input_name.lower())
#     title_clean = re.sub(r'[^a-z0-9 ]', '', title.lower())
#
#     # 1️⃣ Direct full or partial match
#     if input_clean in title_clean or title_clean in input_clean:
#         return True
#
#     # 2️⃣ Token overlap (any word match)
#     input_tokens = input_clean.split()
#     title_tokens = title_clean.split()
#     if any(token in title_tokens for token in input_tokens):
#         return True
#
#     # 3️⃣ Abbreviation check
#     abbreviation = ''.join(word[0] for word in title_tokens)
#     if input_clean == abbreviation.lower():
#         return True
#
#     # 4️⃣ Fuzzy partial match
#     if fuzz.partial_ratio(input_clean, title_clean) >= fuzzy_threshold:
#         return True
#
#     return False
def match_operator(input_name, title, fuzzy_threshold=80):
    # Normalize strings
    input_clean = re.sub(r'[^a-z0-9 ]', '', input_name.lower())
    title_clean = re.sub(r'[^a-z0-9 ]', '', title.lower())

    # 1️⃣ Direct full or partial match (case-insensitive)
    if input_clean in title_clean or title_clean in input_clean:
        return True

    # 2️⃣ Token overlap — require at least 50% match
    input_tokens = set(input_clean.split())
    title_tokens = set(title_clean.split())
    common_tokens = input_tokens & title_tokens
    if len(common_tokens) >= max(1, min(len(input_tokens), len(title_tokens)) // 2):
        return True

    # 3️⃣ Abbreviation check
    abbreviation = ''.join(word[0] for word in title_tokens)
    if input_clean == abbreviation.lower():
        return True

    # 4️⃣ Fuzzy match — stricter check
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

        fee = selector.xpath(
            "//span[@id='ContentPlaceHolder_Header_HeadingBread_Stp_Riepilogo_Label_PrezzoDirittiDiPrenotazione']/text()"
        ).get()

        total_price = selector.xpath(
            "//span[@id='ContentPlaceHolder_Header_HeadingBread_Stp_Riepilogo_Label_PrezzoTotale']/text()"
        ).get()

        return {
            "outward_price": clean_price(first_price),
            "booking_fee": clean_price(fee),
            "total_price": clean_price(total_price),
        }

    def save_the_page(self, response=None, id=None, final_price=False):
        """
        Usecase: To save the result into html page.
        """
        if not final_price:
            file_loc = r"D:\\Prutha\\Projects\\Ferry\\Pagesave\\"
            os.makedirs(file_loc, exist_ok=True)
        else:
            file_loc = r"D:\\Prutha\\Projects\\Ferry\\price_pagesave\\"
            os.makedirs(file_loc, exist_ok=True)
        file_name = f'{file_loc}{id}.html'
        if not os.path.exists(file_name):
            with open(file_name, 'w', encoding='utf-8') as f:
                f.write(response)
        return None
    #
    # def extract_exact_result(self, driver=None, row=None):
    #     """Usecase: process results by submitting the input, return the list of dict of outbound and return data,
    #     Also saves the whole result into HTML page by using `save_the_page()` function."""
    #
    #     response = driver.page_source
    #     self.save_the_page(response=response, id=row['id'])
    #
    #     input_params = json.loads(row['input_params'])
    #     response = Selector(text=response)
    #
    #     all_data = response.xpath("//div[@class='partenze-container-a']/div[contains(@data-partenza-id, '')]")
    #
    #     if all_data:
    #         ferry_operator_price_list = []
    #         for each_div in all_data:
    #             result_id = each_div.xpath(".//@data-partenza-id").get()
    #             if not result_id:
    #                 continue
    #
    #             # Get departure time (relative XPath!)
    #             departure_time = each_div.xpath(".//span[contains(@class, 'ora ')]/text()").get(default="").strip()
    #             take_off_time = str(row['input_date'].strftime("%H:%M"))
    #
    #             # Get ferry operator title (relative XPath!)
    #             ferry_operator_alt = each_div.xpath(".//div[@class='inbox-compagnia']/div/img/@title").get(
    #                 default="").strip()
    #             print("ferry_operator_alt::::::::", ferry_operator_alt)
    #             print("row['ferry_operator']::::::",row['ferry_operator'])
    #             if match_operator(row['ferry_operator'], ferry_operator_alt):
    #                 if departure_time == take_off_time:
    #                     dict_dict = {
    #                         'ferry_operator': row['ferry_operator'],
    #                         'ferry_id': result_id
    #                     }
    #                     print("dict_dict::::",dict_dict)
    #                     if input_params.get('cabin') and input_params['cabin'] != 0:
    #                         try:
    #                             cabin_radio_btn = driver.find_element(By.XPATH,
    #                                                                   "//label/input[@data-tipo-sistemazione='3']/following-sibling::span")
    #                             cabin_radio_btn.click()
    #                         except NoSuchElementException:
    #                             cur.execute("UPDATE uk_input_data SET status='N/A cabin' WHERE id=%s", (row['id'],))
    #                             con.commit()
    #                             print(f"❌ No cabin element found")
    #                             continue
    #                     else:
    #                         # Standard price
    #                         standard_data_radio_btn = driver.find_element(By.XPATH,
    #                             "//label/input[@data-tipo-sistemazione='0']/following-sibling::span")
    #                         standard_data_radio_btn.click()
    #
    #                     book_now_btn = driver.find_element(By.XPATH,"//a[@id='ContentPlaceHolder1_LinkButton_Prenota']")
    #                     book_now_btn.click()
    #                     time.sleep(5)
    #
    #                     self.save_the_page(id=row['id'], response=driver.page_source, final_price=True)
    #                     standard_raw_data=driver.find_element(By.XPATH,"//div[@class='row table-title'][h2[contains(text(), 'Prices summary')]]/following-sibling::div")
    #                     raw_html = standard_raw_data.get_attribute('outerHTML')
    #
    #                     dict_dict['standard_price'] = self.get_price(raw_data=raw_html)
    #                     print("price::::::",dict_dict['standard_price'])
    #                     ferry_operator_price_list.append(dict_dict['standard_price'])
    #
    #             else:
    #                 print(f"No match for {row['ferry_operator']} ↔ {ferry_operator_alt}")
    #         return ferry_operator_price_list
    #         # Pick cheapest option
    #         # if ferry_operator_price_list:
    #         #     if len(ferry_operator_price_list) == 1:
    #         #         ferry_operator_price_list = ferry_operator_price_list[0]
    #         #     else:
    #         #         if input_params.get('cabin') and input_params['cabin'] != 0:
    #         #             ferry_operator_price_list = min(ferry_operator_price_list,
    #         #                                             key=lambda x: x.get('cabin_price', float('inf')))
    #         #         else:
    #         #             ferry_operator_price_list = min(ferry_operator_price_list,
    #         #                                             key=lambda x: x.get('standard_price', float('inf')))
    #         #     return ferry_operator_price_list
    #         # else:
    #         #     return None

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

            all_data = response.xpath("//div[@class='partenze-container-a']/div[contains(@data-partenza-id, '')]")

            if all_data:
                ferry_operator_price_list = []
                for idx,each_div in enumerate(all_data):
                    result_id = each_div.xpath(".//@data-partenza-id").get()
                    if not result_id:
                        continue

                    departure_time = each_div.xpath(".//span[contains(@class, 'ora ')]/text()").get(default="").strip()
                    take_off_time = str(row['input_date'].strftime("%H:%M"))

                    ferry_operator_alt = each_div.xpath(".//div[@class='inbox-compagnia']/div/img/@title").get(
                        default="").strip()

                    if match_operator(row['ferry_operator'], ferry_operator_alt):
                        if departure_time == take_off_time:
                            dict_dict = {
                                'ferry_operator': row['ferry_operator'],
                                'ferry_id': result_id
                            }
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
                            except NoSuchElementException:
                                cur.execute("UPDATE uk_input_data SET status='N/A cabin' WHERE id=%s", (row['id'],))
                                con.commit()
                                print(f"❌ No cabin element found")
                                continue

                            book_now_btn = driver.find_element(By.XPATH,
                                                               "//a[@id='ContentPlaceHolder1_LinkButton_Prenota']")
                            book_now_btn.click()

                            # Wait explicitly for the price summary div to appear
                            WebDriverWait(driver, 10).until(
                                EC.presence_of_element_located(
                                    (By.XPATH, "//div[@class='row table-title'][h2[contains(text(), 'Prices summary')]]")
                                )
                            )

                            self.save_the_page(id=row['id'], response=driver.page_source, final_price=True)

                            standard_raw_data = driver.find_element(
                                By.XPATH,
                                "//div[@class='row table-title'][h2[contains(text(), 'Prices summary')]]/following-sibling::div"
                            )
                            raw_html = standard_raw_data.get_attribute('outerHTML')
                            raw_selector = Selector(text=raw_html)

                            dict_dict['price'] = self.get_price(raw_data=raw_selector)
                            print("price::::::", dict_dict['price'])

                            ferry_operator_price_list.append(dict_dict['price'])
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
        raw_date_input = str(row['input_date'].date().strftime("%d/%m/%Y"))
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
        options.add_argument("--incognito")
        options.add_argument("--log-level=1")
        options.add_argument("--start-maximized")
        prefs = {'profile.default_content_setting_values': {'css': 2}}
        options.add_experimental_option('prefs', prefs)
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
        try:
            driver.get(url)
            WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//button[text()='I accept']"))
            )
            cookie_ele = driver.find_element(By.XPATH, "//button[text()='I accept']")
            if cookie_ele:
                cookie_ele.click()
            if input_params['one_way']:
                one_way_button = driver.find_element(By.XPATH, "//label[@for='input_SoloAndata']")
                one_way_button.click()
                print("clicked--------------")
            # elif input_params['return_bool']:
            #     print("clicked return--------------")
            #     return_trip_button = driver.find_element(By.XPATH, "//input[@id='input_AR']")
            #     return_trip_button.click()

            wait = WebDriverWait(driver, 10)
            depart_input = wait.until(EC.element_to_be_clickable((By.XPATH, "//input[@id='tratte_lista']")))
            depart_input.click()
            depart_input.send_keys(location)
            time.sleep(3)
            driver.save_screenshot(fr'location_suggestion\{row["id"]}_one_way.png')
            sugestion_response = Selector(driver.page_source)
            suggestion_id = None
            time.sleep(2)
            all_suggestion = sugestion_response.xpath("//ul[contains(@id, 'andata')]//li")

            if all_suggestion:
                for loc in all_suggestion:
                    # name_loc = loc.xpath(".//span[@class='porto-arrivo']/text()").get()
                    # if name_loc:
                    #     name_loc = name_loc.strip()
                    #     print("name_loc in if:::::",name_loc)
                    #     if name_loc.startswith(return_location[:2]):
                    #         print("return_location:::::::::",return_location[:2])
                    #         print("loc::::::::",loc)
                    #         suggestion_id = loc.xpath(".//@id").get()
                    #         print("suggestion_id:::::::::",suggestion_id)
                    #         break
                    arrival_city = "".join(loc.xpath(".//span[@class='porto-arrivo']//text()").getall()).strip()
                    print("arrival_city:::::",arrival_city)
                    # if arrival_city.lower().startswith(return_location[:5].lower()):
                    threshold = 70
                    if fuzz.partial_ratio(arrival_city.lower(), return_location.lower()) > threshold:
                        # Match found
                        suggestion_id = loc.xpath(".//@id").get() or loc.xpath(".//@data-trattaid").get()
                        print(f"✅ Match found: Arrival = {arrival_city}, ID = {suggestion_id}")
                        break

                # if not suggestion_id:
                #     for loc in all_suggestion:
                #         name_loc = loc.xpath(".//span[@class='port']/text()").get()
                #         print("name_loc in else:::::", name_loc)
                #         if " " in name_loc:
                #             name_loc = name_loc.split()
                #             if name_loc[0].startswith(return_location[:2]) or name_loc[-1].startswith(
                #                     return_location[:2]):
                #                 suggestion_id = loc.xpath(".//@id").get()
                #                 print("suggestion_id:::::::::", suggestion_id)
                #                 break
                if not suggestion_id:
                    for loc in all_suggestion:
                        name_loc = loc.xpath(".//span[@class='port']/text()").get(default="").strip()
                        if name_loc:
                            words = name_loc.split()
                            if any(word.lower().startswith(return_location[:2].lower()) for word in words):
                                suggestion_id = loc.xpath(".//@id").get() or loc.xpath(".//@data-trattaid").get()
                                print(f"🔁 Fallback match: Port = {name_loc}, ID = {suggestion_id}")
                                break

            if not suggestion_id:
                cur.execute("update uk_input_data set status='N/A Location' where id=%s", (row['id'],))
                con.commit()
                print("❌ No Location Found.")
                return None

            wait = WebDriverWait(driver, 10)
            try:
                suggestion_xpath = f'//li[contains(@class, "ui-menu-item") and @data-trattaid={suggestion_id}]'
                suggestion = wait.until(EC.presence_of_element_located((By.XPATH, suggestion_xpath)))
                driver.execute_script("arguments[0].scrollIntoView(true);", suggestion)
                time.sleep(0.5)
                wait.until(EC.element_to_be_clickable((By.XPATH, suggestion_xpath))).click()
            except Exception as e:
                print(f"Error clicking suggestion: {e}")
            driver.execute_script(f"document.getElementById('arrival').value = '{raw_date_input}';")
            time.sleep(5)

            if input_params.get('return_bool'):
                time.sleep(0.5)
                re_loc_input = driver.find_element(By.XPATH, "//input[contains(@name, 'ReturnName')]")
                re_loc_input.click()
                re_loc_input.clear()
                re_loc_input.send_keys(" ")
                WebDriverWait(driver, 10).until(
                    EC.visibility_of_element_located((By.XPATH, "//ul[contains(@id, 'autoComplete_list_2')]//li"))
                )
                first_suggestion = driver.find_element(By.XPATH, "//ul[contains(@id, 'autoComplete_list_2')]//li[1]")
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", first_suggestion)
                WebDriverWait(driver, 5).until(
                    EC.element_to_be_clickable((By.XPATH, "//ul[contains(@id, 'autoComplete_list_2')]//li[1]")))
                first_suggestion.click()

                return_trip_date = row['second_date']  # + timedelta(days=2)
                return_trip_date = return_trip_date.strftime("%d/%m/%Y")
                driver.execute_script(f"document.getElementById('data2Input').value = '{return_trip_date}';")
                print("date selected......")
                time.sleep(0.5)

            # open the passenger box
            WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//input[@id='input_NumeroPaxAndata']")))
            open_passenger_box = driver.find_element(By.XPATH, "//input[@id='input_NumeroPaxAndata']")
            open_passenger_box.click()
            print("open_passenger_box clicked")
            time.sleep(2)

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

                    # final_button = driver.find_element(By.XPATH,
                    #                                    "//a[@onclick='return ctrlMotore();']//i[@class='submicon flaticon-next']")
                    # final_button.click()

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

            # driver.execute_script("window.scrollBy(0, 300);")

            search_btn = driver.find_element(By.XPATH,"//a[@id='ContentPlaceHolder1_bookingmapConfronto_motoreauto_Button_Cerca']")
            search_btn.click()
            # search_btn = driver.find_element(By.XPATH,
            #                                  "//a[@id='ContentPlaceHolder1_bookingmapConfronto_motoreauto_Button_Cerca']")
            # search_btn.click()
            time.sleep(7)
            # now extract the all results and find perfect one. i am using function to keep code moduler and clean.
            WebDriverWait(driver, 15).until(
                EC.visibility_of_element_located((By.XPATH, '//div[@class="col-xs-12 sfondo xs-gutter-5"]'))
            )

            # WebDriverWait(driver, 15).until(
            #     EC.visibility_of_element_located((By.XPATH, '//div[@class="partenze-container-a"]'))
            # )
            # Scroll to the bottom of the page
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")

            extracted_data = self.extract_exact_result(row=row, driver=driver)

            if extracted_data:
                price_info = extracted_data[0] if isinstance(extracted_data, list) else extracted_data
                row['final_price'] = str(price_info.get('total_price', ''))
                row['first_price'] = str(price_info.get('outward_price', ''))
                row['fees'] = str(price_info.get('booking_fee', ''))
                row.pop('status')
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
    # excel_df = pd.read_excel(r"E:\PROJECT_SCRIPT\traghettilines\updated_file.xlsx")
    # excel_df['id'] = excel_df['id'].astype(int)
    con = pymysql.connect(user='root', host='localhost', password='actowiz', database='traghettilines')
    cur = con.cursor(pymysql.cursors.DictCursor)
    cur.execute("SELECT * FROM uk_input_data WHERE status = 'pending' AND original_input LIKE '%one way' AND input_date >= CURRENT_DATE;")
    # cur.execute("SELECT * FROM uk_input_data WHERE status='yet' limit 1")
    db_rows = cur.fetchall()
    # result = []
    # for row in db_rows:
    #     row_id = int(row['id'])
    #     match = excel_df[excel_df['id'] == row_id]
    #     if not match.empty and pd.notnull(match.iloc[0]['second_date']):
    #         sec_date = match.iloc[0]['second_date']
    #         if hasattr(sec_date, 'to_pydatetime'):
    #             row['second_date'] = sec_date.to_pydatetime()
    #         else:
    #             row['second_date'] = datetime.combine(sec_date, time.min)
    #     result.append(row)
    # print(result)
    scraped_obj = InputScraper(all_input=db_rows)
    scraped_obj.main()

