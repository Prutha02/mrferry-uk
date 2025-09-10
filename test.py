# # # import pandas as pd
# # # #
# # # # # File paths
# # # # file1_path = r'uk_return_trip.xlsx'
# # # # file2_path = r'directferries_05_08_2025.csv'
# # # #
# # # # # Load both datasets
# # # # df1 = pd.read_excel(file1_path)
# # # # df2 = pd.read_csv(file2_path)
# # # #
# # # # # Normalize column names
# # # # df1.columns = df1.columns.str.strip().str.lower()
# # # # df2.columns = df2.columns.str.strip().str.lower()
# # # #
# # # # # Clean up key fields for reliable matching (remove spaces, make lowercase)
# # # # def clean_columns(df, cols):
# # # #     for col in cols:
# # # #         df[col] = df[col].astype(str).str.strip().str.lower()
# # # #     return df
# # # # df1 = clean_columns(df1, ['route', 'ferry_operator', 'country_code', 'currency'])
# # # # df2 = clean_columns(df2, ['route', 'ferry_operator', 'country_code', 'currency'])
# # # #
# # # # # Convert input_date in both files to datetime (specify format if known)
# # # # df1['input_date'] = pd.to_datetime(df1['input_date'], dayfirst=True, errors='coerce')
# # # # df2['input_date'] = pd.to_datetime(df2['input_date'], dayfirst=True, errors='coerce')
# # # #
# # # # # Rename second date column
# # # # if 'second date' in df2.columns:
# # # #     df2.rename(columns={'second date': 'second_date'}, inplace=True)
# # # #
# # # # # Merge on all 5 columns
# # # # merged = pd.merge(
# # # #     df1,
# # # #     df2[['route', 'ferry_operator', 'country_code', 'currency', 'input_date', 'second_date']],
# # # #     on=['route', 'ferry_operator', 'country_code', 'currency', 'input_date'],
# # # #     how='left'
# # # # )
# # # # merged.to_excel('returndate.xlsx')
# # # # # # quit()
# # # # #
# # # # # # Save output
# # # # output_file = 'returndate.xlsx'
# # # # merged.to_excel(output_file, index=False)
# # # #
# # # # print(f"✅ Merged file with 'second_date' saved as '{output_file}'")
# # # df = pd.read_excel("returndate.xlsx")
# # #
# # # # Convert column to datetime
# # # df['second_date'] = pd.to_datetime(df['second_date'], errors='coerce')
# # #
# # # # If you only want the date (no time)
# # # df['second_date'] = df['second_date'].dt.date
# # # df.to_excel("returndate.xlsx",index=False)
# # import re
# # from fuzzywuzzy import fuzz
# #
# #
# # import re
# # from fuzzywuzzy import fuzz
# #
# # def match_operator(input_name, title, fuzzy_threshold=80):
# #     stopwords = {"del", "di", "de", "la", "le", "of", "the", "da", "do"}
# #
# #     # Normalize strings
# #     input_clean = re.sub(r'[^a-z0-9 ]', '', input_name.lower())
# #     title_clean = re.sub(r'[^a-z0-9 ]', '', title.lower())
# #
# #     # Direct full or partial match
# #     if input_clean in title_clean or title_clean in input_clean:
# #         return True
# #
# #     # Token overlap (using sets here is fine)
# #     input_tokens_set = set(input_clean.split())
# #     title_tokens_set = set(title_clean.split())
# #     common_tokens = input_tokens_set & title_tokens_set
# #     if len(common_tokens) >= max(1, min(len(input_tokens_set), len(title_tokens_set)) // 2):
# #         return True
# #
# #     # Abbreviation match (preserve order for abbrev)
# #     title_tokens_list = title_clean.split()
# #     abbrev = ''.join(word[0] for word in title_tokens_list if word not in stopwords)
# #     if input_clean == abbrev.lower():
# #         return True
# #
# #     # Reverse abbreviation check
# #     input_tokens_list = input_clean.split()
# #     input_abbrev = ''.join(word[0] for word in input_tokens_list if word not in stopwords)
# #     if input_abbrev == title_clean.replace(" ", ""):
# #         return True
# #
# #     # Fuzzy match
# #     if fuzz.ratio(input_clean, title_clean) >= fuzzy_threshold:
# #         return True
# #
# #     return False
# #
# #
# #
# # print(match_operator("NLG", "Navigazione Libera del Golfo"))
# # # True
#
#
# import pandas as pd
#
# # Load both files
# df1 = pd.read_excel(r"returndate.xlsx")
# df2 = pd.read_csv(r"uk_traghettilines_return_trip.csv")
#
# # Normalize column names
# df1.columns = df1.columns.str.strip().str.lower()
# df2.columns = df2.columns.str.strip().str.lower()
#
# # Merge
# merged_df = pd.merge(
#     df2,
#     df1[['id', 'second_date']],
#     how='left',
#     on='id'
# )
#
# # Save
# merged_df.to_csv(r"updated_retrun_output_us.csv", index=False)
#
# print("✅ Merge complete!")

# import pandas as pd
#
# # Load Excel file
# df = pd.read_excel("all_input_data.xlsx")
#
# # Column name for status
# status_col = "status"
#
# # Update all pending → done
# df.loc[df[status_col].str.lower() == "pending", status_col] = "N/A"
# df[status_col] = df[status_col].fillna("N/A")
# # Save updated file
# df.to_excel("output.xlsx", index=False)
#
# print("All 'pending' statuses updated to 'done'.")
#
#
# import pandas as pd
#
# # Read your main file (keep all columns)
# data_df = pd.read_excel("output.xlsx")
#
# # Read the file with extra price data
# prices_df = pd.read_excel("data.xlsx")
#
# # Make sure 'id' is consistent
# data_df['id'] = data_df['id'].astype(str).str.strip()
# prices_df['id'] = prices_df['id'].astype(str).str.strip()
#
# # Merge while keeping ALL columns from data_df
# merged_df = data_df.merge(
#     prices_df[['id', 'final_price', 'first_price', 'fees']],
#     on='id',
#     how='left'
# )
# merged_df = merged_df.fillna("N/A")
# # Save the merged data
# merged_df.to_excel("output.xlsx", index=False)
#
# print("✅ output.xlsx created with all columns from data.xlsx plus final_price, first_price, and fees.")


import pandas as pd

csv_file = "uk_return_trip.csv"
xlsx_file = "output.xlsx"

# Read files
df_csv = pd.read_csv(csv_file)
df_xlsx = pd.read_excel(xlsx_file)

# Make sure IDs match in type
df_csv['ID'] = df_csv['ID'].astype(str)
df_xlsx['id'] = df_xlsx['id'].astype(str)

# Merge by ID, keeping all rows from Excel
merged = pd.merge(
    df_xlsx,
    df_csv[['ID', 'Second Date']],
    left_on='id',
    right_on='ID',
    how='left'
)

# Remove the extra 'ID' column from CSV after merge
merged.drop(columns=['ID'], inplace=True)
merged = merged.fillna("N/A")
# Save result
merged.to_excel("output_with_second_date.xlsx", index=False)
print("✅ File saved as output_with_second_date.xlsx")

