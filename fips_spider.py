import openpyxl
from selenium.webdriver.firefox.firefox_binary import FirefoxBinary
from seleniumrequests import Firefox
from datetime import datetime, timedelta
from dotenv import load_dotenv
import json
from math import floor
import os
from pathlib import Path
import signal
import time
from timeit import default_timer as timer
from typing import List, Any

from filter import Filter
from program import Program

class FipsSpider():
    base_url = 'https://fips.ru/'
    state_dir = 'output'
    state_file = 'state.json'
    entry_url = 'iiss/db.xhtml'
    search_url = 'iiss/search.xhtml'
    programs: List[Program] = []
    output_col_titles = ['дата регистрации','№ свидетельства', 'тип', 'название', 'авторы', 'правообладатель', 'реферат']
    
    def __init__(self):
        # Load the environment variables from the .env file
        load_dotenv(Path('.') / '.env', verbose=True, override=True)
        os.makedirs(self.state_dir, exist_ok=True)
        self.state_path = Path(self.state_dir) / self.state_file
        self.ids_seen = set()
        self.start_time = timer()
        self.programs_seen = 0
        self.authors_seen = 0
        self.authors_at_start = 0
        self.total_authors = 0
        self.authors: List[str] = []
        self.next_index = 0
        # чтобы save_state успел отработать при принудительном завершении (kill)
        signal.signal(signal.SIGTERM, self._handle_sigterm)
        firefox_path = os.environ.get('firefox_binary')
        print(f'{firefox_path=}')
        #assert(firefox_path is not None)
        self.driver = Firefox() if firefox_path is None else Firefox(firefox_binary=FirefoxBinary(firefox_path))
        self.programs_skipped = 0
        self.driver.get(self.base_url + self.entry_url)
        assert(self.driver.title == 'Информационно-поисковая система')
        self.driver.find_element_by_xpath('//form/div[7]').click()
        self.driver.find_element_by_id('db-selection-form:dbsGrid9:0:dbsGrid9checkbox').click()
        self.driver.implicitly_wait(1)
        self.driver.find_element_by_class_name('save').click()
        self.driver.implicitly_wait(3)

    def add_program(self, program):
        self.programs_seen += 1
        if program.id in self.ids_seen:
            pass
            # print(f'пропущена программа {program.id} (уже найдена у другого автора)')
        else:
            self.ids_seen.add(program.id)
            self.programs += [program]

    def parse_program(self):
        res = Program()
        try:
            res.id = self.driver.find_element_by_xpath('//td[@id="top4"]/a').get_attribute("innerHTML")
            res.reg_date = self.driver.find_element_by_xpath('//p[contains(text(),"Дата регистрации:")]/b').get_attribute("innerHTML")
            res.title = self.driver.find_element_by_xpath('//div[@id="mainDoc"]/p[1]/b').get_attribute("innerHTML")
            res.referat = self.driver.find_element_by_xpath('//div[@id="mainDoc"]/p[2]').get_attribute("innerHTML")
            res.authors = self.driver.find_element_by_xpath('//td[@id="bibl"]/p[1]/b').get_attribute("innerHTML")
            res.owner = self.driver.find_element_by_xpath('//td[@id="bibl"]/p[2]/b').get_attribute("innerHTML")
        except Exception as e:
            print(f'ошибка обработки: {e}')
            return None
        # print(f'found {res.id=}')
        # print(f'found {res.authors=}')
        # print(f'found {res.owner=}')
        return res

    def fetch_author_programs(self, credentials: str):
        self.authors_seen += 1
        # переходим на страницу поиска
        self.driver.get(self.base_url + self.search_url)
        # ждем загрузки DOM для очистки поля с автором
        self.driver.implicitly_wait(1)
        try:
            # вбиваем имя автора и нажимаем поиск
            search_input = self.driver.find_element_by_xpath('//input[contains(@id,"fields:5")]')
            search_input.clear()
            search_input.send_keys(f'"{credentials}"')
            self.driver.find_element_by_class_name('save').click()
            self.driver.implicitly_wait(1)
        except Exception as e:
            sleep_time = 5
            print(f'Ошибка ({e}): не удалось ввести в поиск автора {credentials}, пропускаем его. \
                  Пауза выполнения программы на {sleep_time} с.')
            time.sleep(sleep_time)

        try:
            # открываем ссылку на первую программу
            first_program = self.driver.find_element_by_xpath('//a[@class="tr"]')
            #print(f'found first program {first_program}')
            is_done = False
            self.driver.get(first_program.get_attribute("href"))
        except Exception:
            # print(f'у автора {credentials} программы не найдены')
            is_done = True

        # в цикле пробегаем по всем страницам
        while not is_done:
            program = self.parse_program()
            if program is not None:
                # если правообладатель в белом списке, добавляем программу
                if Filter.is_whitelisted(program.owner):
                    self.add_program(program)
                # иначе, если правообладатель не в черном списке, также добавляем программу
                elif not Filter.is_blacklisted(program.owner):
                    self.add_program(program)
                else:
                    self.programs_skipped += 1
                    #print(f"пропущена программа: п: {program.owner}, a: {program.authors}")
            progress = f'{(self.authors_seen*100/self.total_authors):.2f}'
            done_now = max(1, self.authors_seen - self.authors_at_start)
            speed = ((timer() - self.start_time)/done_now)
            remains = floor((self.total_authors-self.authors_seen)*speed)
            print(f'[{progress}%][{speed:.1f} с/авт.][осталось ~{timedelta(seconds=remains)}][Программ: {len(self.programs)}][Пропущено: {self.programs_skipped}] Автор #{self.authors_seen} {credentials.split()[0]} (из {self.total_authors}).', end='\r')
            try:
                next_page = self.driver.find_element_by_xpath('//a[@class="ui-link ui-widget modern-page-next"]')
                next_page.click()
            except Exception:
                # срабатывает, когда не удалось нажать/найти кнопку следующей программы, т.е. поиск закончен
                is_done = True

    def fetch(self):
        self.start_time = timer()
        self.authors_at_start = self.authors_seen
        while self.next_index < len(self.authors):
            author = self.authors[self.next_index]
            try:
                self.fetch_author_programs(author)
            except BaseException as e:
                self.save_state()
                print(f'\nВыполнение прервано на авторе #{self.next_index + 1} из {len(self.authors)} ({author}): {type(e).__name__}: {e}')
                print(f'Прогресс сохранен в {self.state_path}, перезапустите программу для продолжения с этого автора.')
                raise
            self.next_index += 1
            self.save_state()

    def write_output(self, file_name: str) -> None:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(self.output_col_titles)
        for program in self.programs:
            ws.append([program.reg_date,
                       program.id,
                       program.kind,
                       program.title,
                       program.authors,
                       program.owner,
                       program.referat])
        wb.save(Path(self.state_dir) / (file_name + '.xlsx'))

    def save_state(self) -> None:
        data = {
            'authors': self.authors,
            'next_index': self.next_index,
            'ids_seen': sorted(self.ids_seen),
            'programs': [program.to_dict() for program in self.programs],
        }
        # атомарная запись: сначала во временный файл, затем переименование
        tmp_path = self.state_path.with_suffix('.tmp')
        with open(tmp_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
        tmp_path.replace(self.state_path)

    def load_state(self) -> bool:
        if not self.state_path.exists():
            return False
        try:
            with open(self.state_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            self.authors = data['authors']
            self.next_index = data['next_index']
            self.ids_seen = set(data['ids_seen'])
            self.programs = [Program.from_dict(d) for d in data['programs']]
        except Exception as e:
            print(f'ошибка чтения файла состояния ({e}), выполняется новый запуск')
            return False
        return True

    def clear_state(self) -> None:
        try:
            os.remove(self.state_path)
        except FileNotFoundError:
            pass

    def _handle_sigterm(self, signum, frame) -> None:
        raise KeyboardInterrupt
 
    def parse_dir(self, dir_name: str) -> None:
        self.total_authors = 0
        files = []
        files += [fname for fname in os.listdir(dir_name) if fname.endswith('.xlsx')]
        print(f'файлы для обработки: {files}')
        payload = []
        for file in files:
            try:
                wb = openpyxl.load_workbook(Path(dir_name, file))
                ws = wb.active
                if ws is None:
                    continue
                fios = []
                fio_col = next((col for col in ws.iter_cols(1, ws.max_column) if 'фио' in str(col[0].value).lower()), None)
                if fio_col is None:
                    print(f'файл {file} не содержит ФИО в заголовках!')
                    continue      
                fio_col_idx = fio_col[0].col_idx
                print(f'ФИО в стобце {fio_col_idx}')
                for row in ws.iter_rows(2, ws.max_row):
                    fio = row[fio_col_idx - 1].value
                    if fio is None:
                        break
                    fio = str(fio).strip()
                    if fio == '':
                        print(f'некорректное имя в строке {row[fio_col_idx - 1].row}')
                        continue
                    fios += [fio]
                print(f'добавлено {len(fios)} имен из {file}')
                self.total_authors += len(fios)
                payload += [fios]
            except Exception as e:
                print(f'ошибка при обработке файла: {e}')
        return payload

    def process_dir(self, dir_name: str) -> None:
        if self.load_state():
            self.total_authors = len(self.authors)
            self.authors_seen = self.next_index
            print(f'Найдено сохранение состояния: обработано {self.next_index} из {self.total_authors} авторов, выгружено {len(self.programs)} программ.')
            if self.next_index < self.total_authors:
                print(f'Продолжаем с автора #{self.next_index + 1}.')
        else:
            payload = self.parse_dir(dir_name)
            self.authors = [author for names in payload for author in names]
            self.next_index = 0
            self.total_authors = len(self.authors)
            print(f'К обработке {self.total_authors} авторов.')
        start = timer()
        self.fetch()
        elapsed_time = timer() - start
        now = datetime.now()
        self.write_output(f'Поиск_{now.year}-{now.month}-{now.day}')
        self.clear_state()
        print(f'\nРАБОТА ЗАВЕРШЕНА. Выгружено {len(self.programs)} программ.')
        print(f'Время работы {timedelta(seconds=elapsed_time)}. Производительность: {(elapsed_time/max(1, self.authors_seen - self.authors_at_start)):.2f} сек./автор.')