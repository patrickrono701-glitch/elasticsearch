import psycopg2
import pandas as pd

# Load Excel
file_path = "/media/patkip/New Volume/pat projects/elasticsearch/Accredited Suppliers 03-10-2025 0704.xlsx"
df = pd.read_excel(file_path)

# Clean column names
df.columns = (
    df.columns.str.strip()
              .str.lower()
              .str.replace(r'[^0-9a-zA-Z]+', '_', regex=True)
              .str.strip('_')
)

print("✅ Cleaned Columns:", df.columns.tolist())

# --- Convert date columns directly ---
if 'approval_renewal_date' in df.columns:
    df['approval_renewal_date'] = pd.to_datetime(df['approval_renewal_date'], errors="coerce").dt.date

if 'expires_on' in df.columns:
    df['expires_on'] = pd.to_datetime(df['expires_on'], errors="coerce").dt.date

print("✅ Parsed Dates Preview:")
print(df[['approval_renewal_date', 'expires_on']].head(20))

# --- Connect to Postgres ---
conn = psycopg2.connect(
    dbname="patrick",
    user="postgres",
    password="Patrick@2025",
    host="localhost",
    port="5432"
)
cur = conn.cursor()

# Get actual DB columns
cur.execute("""
    SELECT column_name
    FROM information_schema.columns
    WHERE table_name = 'accredited_suppliers'
""")
db_cols = [r[0] for r in cur.fetchall()]
print("📌 DB Columns:", db_cols)

# Align column names: map Excel col -> DB col
col_map = {
    'approval_renewal_date': 'approval_date',  # rename to match DB schema
    'expires_on': 'expires_on',
    'company': 'company',
    'county': 'county',
    'company_email': 'company_email',
    'accreditation_type': 'accreditation_type',
    'grade': 'grade',
    'certificate_serial': 'certificate_serial'
}

common_cols = [col_map[c] for c in df.columns if c in col_map and col_map[c] in db_cols]
df = df[[c for c in df.columns if c in col_map]]

print("🔗 Matching Columns Used:", common_cols)

# --- Insert Data ---
inserted, skipped = 0, 0
for i, row in df.iterrows():
    try:
        values = [row[c] for c in df.columns if c in col_map]
        placeholders = ', '.join(['%s'] * len(common_cols))
        cur.execute(f"""
            INSERT INTO accredited_suppliers ({', '.join(common_cols)})
            VALUES ({placeholders})
        """, values)
        inserted += 1
    except Exception as e:
        print(f"⚠️ Skipped row {i}: {e}")
        skipped += 1

conn.commit()
cur.close()
conn.close()

print(f"✅ Done! Inserted {inserted} rows, skipped {skipped} rows.")
