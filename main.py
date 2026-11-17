from fips_spider import FipsSpider
from datetime import datetime

def main():
    fips = FipsSpider()
    try:
        fips.process_dir('input')
    except KeyboardInterrupt:
        return
    now = datetime.now()
    fips.write_output(f'Поиск_{now.year}-{now.month}-{now.day}')

main()