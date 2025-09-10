import pandas as pd
from sqlalchemy import create_engine

def main():
    excel_file = 'filtered_output_UK.xlsx'
    df = pd.read_excel(excel_file)

    # Step 2: Set up SQLAlchemy engine
    database_url = 'mysql+pymysql://root:actowiz@localhost/traghettilines'
    engine = create_engine(database_url)

    # Step 3: Insert data into the database
    table_name = 'input_data'
    df.to_sql(table_name, con=engine, if_exists='replace', index=False)

print("Data inserted successfully!")
if __name__ == '__main__':
    main()