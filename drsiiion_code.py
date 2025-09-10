from decimal import Decimal
import pandas as pd
import pymysql
import json
import os
from parsel import Selector
import re
from rapidfuzz import fuzz
from datetime import datetime, time
from DrissionPage import ChromiumPage, ChromiumOptions


def match_operator(input_name, title, fuzzy_threshold=80):
    input_clean = re.sub(r'[^a-z0-9 ]', '', input_name.lower())
    title_clean = re.sub(r'[^a-z0-9 ]', '', title.lower())

    if input_clean in title_clean or title_clean in input_clean:
        return True

    input_tokens = set(input_clean.split())
    title_tokens = set(title_clean.split())
    common_tokens = input_tokens & title_tokens
    if len(common_tokens) >= max(1, min(len(input_tokens), len(title_tokens)) // 2):
        return True

    abbreviation = ''.join(word[0] for word in title_tokens)
    if input_clean == abbreviation.lower():
        return True

    return fuzz.ratio(input_clean, title_clean) >= fuzzy_threshold


class InputScraper:
    def __init__(self, all_input=[]):
        self.all_inputs = all_input

    def save_item_db(self, item=None):
        cols = "`, `".join(item.keys())
        cols = f"`{cols}`"
        placeholders = ", ".join(["%s"] * len(item))
        values = tuple(item.values())
        query = f"INSERT INTO uk_data ({cols}) VALUES ({placeholders})"
        cur.execute(query, values)
        con.commit()
        cur.execute('UPDATE uk_input_data SET status="Done" WHERE id=%s', (item['id'],))
        con.commit()
        print("✅ Inserted", item['id'])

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
                decimal_value = Decimal(price_str)
                return decimal_value.quantize(Decimal("0.00"))
            except Exception:
                return None

        selector = raw_data if isinstance(raw_data, Selector) else Selector(text=raw_data)
        first_price = selector.xpath("//span[@id='ContentPlaceHolder_Header_HeadingBread_Stp_Riepilogo_Label_PrezzoAndata']/text()").get()
        fee = selector.xpath("//span[@id='ContentPlaceHolder_Header_HeadingBread_Stp_Riepilogo_Label_PrezzoDirittiDiPrenotazione']/text()").get()
        total_price = selector.xpath("//span[@id='ContentPlaceHolder_Header_HeadingBread_Stp_Riepilogo_Label_PrezzoTotale']/text()").get()

        return {
            "outward_price": clean_price(first_price),
            "booking_fee": clean_price(fee),
            "total_price": clean_price(total_price),
        }

    def save_the_page(self, response=None, id=None, final_price=False):
        base_path = r"D:\\Prutha\\Projects\\Ferry\\price_pagesave\\" if final_price else r"D:\\Prutha\\Projects\\Ferry\\Pagesave\\"
        os.makedirs(base_path, exist_ok=True)
        file_name = f'{base_path}{id}.html'
        if not os.path.exists(file_name):
            with open(file_name, 'w', encoding='utf-8') as f:
                f.write(response)

    def extract_exact_result(self, page: ChromiumPage, row=None):
        response = page.html
        self.save_the_page(response=response, id=row['id'])
        current_date = datetime.now().date()
        if row['input_date'].date() < current_date:
            return None

        input_params = json.loads(row['input_params'])
        response_sel = Selector(text=response)
        all_data = response_sel.xpath("//div[@class='partenze-container-a']/div[contains(@data-partenza-id, '')]")

        if not all_data:
            return None

        for idx, each_div in enumerate(all_data):
            result_id = each_div.xpath(".//@data-partenza-id").get()
            if not result_id:
                continue

            departure_time = each_div.xpath(".//span[contains(@class, 'ora ')]/text()").get(default="").strip()
            take_off_time = str(row['input_date'].strftime("%H:%M"))
            ferry_operator_alt = each_div.xpath(".//div[@class='inbox-compagnia']/div/img/@title").get(default="").strip()

            if match_operator(row['ferry_operator'], ferry_operator_alt):
                if departure_time == take_off_time:
                    try:
                        if input_params.get('cabin') and input_params['cabin'] != 0:
                            cabin_btn = page.ele("//label/input[@data-tipo-sistemazione='3']/following-sibling::span", timeout=10)
                            if cabin_btn:
                                cabin_btn.click()
                        else:
                            standard_btns = page.eles("//label/input[@data-tipo-sistemazione='0']/following-sibling::span")
                            if standard_btns:
                                standard_btns[idx if len(standard_btns) > 1 else 0].click()
                    except Exception:
                        cur.execute("UPDATE uk_input_data SET status='N/A cabin' WHERE id=%s", (row['id'],))
                        con.commit()
                        continue
                else:
                    cur.execute("UPDATE uk_input_data SET status='N/A' WHERE id=%s", (row['id'],))
                    con.commit()
            else:
                continue

        return None

    def run(self, row):
        location_org = row['route']
        raw_date_input = str(row['input_date'].date().strftime("%d/%m/%Y"))
        raw_return_date_input = str(row['second_date'].date().strftime("%d/%m/%Y"))
        location = location_org.split("-")[0].capitalize()
        return_location = location_org.split("-")[-1].capitalize()
        location_clean = re.sub(r"\s*\([^)]*\)", "", location_org).strip()
        origin, destination = [part.strip().lower() for part in location_clean.split("-")]
        origin = re.sub(r'\bnice\b', 'nizza', origin, flags=re.IGNORECASE)
        destination = re.sub(r'\bnice\b', 'nizza', destination, flags=re.IGNORECASE)

        input_params = json.loads(row['input_params'])

        co = ChromiumOptions().set_argument('--start-maximized')
        page = ChromiumPage(co)
        page.get('https://www.misterferry.co.uk/')

        # Accept cookies
        accept_btn = page.ele("//button[text()='I accept']", timeout=8)
        if accept_btn:
            accept_btn.click()

        # Round trip selection
        if input_params['return_bool']:
            return_btn = page.ele("//label[@for='input_AR']", timeout=8)
            if return_btn:
                return_btn.click()

        # Departure input
        depart_input = page.ele("//input[@id='tratte_lista']", timeout=8)
        if depart_input:
            depart_input.click()
            depart_input.input(location)

        suggestion_id = None
        suggestion_list = Selector(text=page.html).xpath("//ul[contains(@id, 'andata')]//li")
        for loc in suggestion_list:
            arrival_city = "".join(loc.xpath(".//span[@class='porto-arrivo']//text()").getall()).strip()
            if fuzz.partial_ratio(arrival_city.lower(), return_location.lower()) > 70:
                suggestion_id = loc.xpath(".//@data-trattaid").get()
                break
        if suggestion_id:
            sugg_ele = page.ele(f"//li[@data-trattaid='{suggestion_id}']", timeout=8)
            if sugg_ele:
                sugg_ele.click()
        else:
            cur.execute("UPDATE uk_input_data SET status='N/A Location' WHERE id=%s", (row['id'],))
            con.commit()
            return

        # Return input
        return_input = page.ele("//input[@id='tratte_lista_rit']", timeout=8)
        if return_input:
            return_input.click()
            return_input.input(return_location)

        suggestion_id = None
        suggestion_list = Selector(text=page.html).xpath("//ul[contains(@id, 'ritorno')]//li")
        for loc in suggestion_list:
            arrival_city = "".join(loc.xpath(".//span[@class='porto-arrivo']//text()").getall()).strip()
            if fuzz.partial_ratio(arrival_city.lower(), location.lower()) > 70:
                suggestion_id = loc.xpath(".//@data-trattaid").get()
                break
        if suggestion_id:
            sugg_ele = page.ele(f"(//li[@data-trattaid='{suggestion_id}'])[2]", timeout=8)
            if sugg_ele:
                sugg_ele.click()
        else:
            cur.execute("UPDATE uk_input_data SET status='N/A Location' WHERE id=%s", (row['id'],))
            con.commit()
            return

        # Dates
        page.run_js(f"document.getElementById('arrival').value = '{raw_date_input}';")
        page.run_js(f"document.getElementById('departure').value = '{raw_return_date_input}';")

        # Passengers
        pax_input = page.ele("//input[@id='input_NumeroPaxAndata']", timeout=8)
        if pax_input:
            pax_input.click()

        # Search
        search_btn = page.ele("//a[@id='ContentPlaceHolder1_bookingmapConfronto_motoreauto_Button_Cerca']", timeout=8)
        if search_btn:
            search_btn.click()

        self.extract_exact_result(page=page, row=row)

    def main(self):
        if self.all_inputs:
            for raw in self.all_inputs:
                self.run(row=raw)


if __name__ == "__main__":
    excel_df = pd.read_excel(r"returndate.xlsx")
    excel_df['id'] = excel_df['id'].astype(int)

    con = pymysql.connect(user='root', host='localhost', password='actowiz', database='traghettilines')
    cur = con.cursor(pymysql.cursors.DictCursor)

    cur.execute("SELECT * FROM uk_input_data WHERE original_input LIKE '%return trip' AND input_date >= CURRENT_DATE AND STATUS='pending' LIMIT 1;")
    db_rows = cur.fetchall()

    result = []
    for row in db_rows:
        row_id = int(row['id'])
        match = excel_df[excel_df['id'] == row_id]
        if not match.empty and pd.notnull(match.iloc[0]['second_date']):
            sec_date = match.iloc[0]['second_date']
            row['second_date'] = sec_date.to_pydatetime() if hasattr(sec_date, 'to_pydatetime') else datetime.combine(sec_date, time.min)
        result.append(row)

    scraped_obj = InputScraper(all_input=result)
    scraped_obj.main()
