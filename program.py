import re

class Program:
    # as per recommendation from @freylis, compile once only
    CLEANR = re.compile('<.*?>')  # удаляет тэги и содержимое
    CLEANTABS = re.compile('\n\t+') # для замены табов и новых строк
    CLEANDOUBLEWS = re.compile('\s\s+') # для замены мульти пробелов

    def __init__(self):
        self.id = None
        self.kind = 'ПрЭВМ'
        self.reg_date = ''
        self.title = ''
        self.__referat = ''
        self.__authors = ''
        self.__owner = ''

    def to_dict(self) -> dict:
        return {'id': self.id, 'kind': self.kind, 'reg_date': self.reg_date,
                'title': self.title, 'authors': self.authors,
                'owner': self.owner, 'referat': self.referat}

    @staticmethod
    def from_dict(data: dict) -> 'Program':
        program = Program()
        program.id = data['id']
        program.kind = data.get('kind', 'ПрЭВМ')
        program.reg_date = data['reg_date']
        program.title = data['title']
        program.referat = data['referat']
        program.authors = data['authors']
        program.owner = data['owner']
        return program
    
    @property
    def referat(self):
        return self.__referat
    
    @referat.setter
    def referat(self, value: str):
        self.__referat = value.replace('<b>Реферат:</b><br>','')

    @property
    def authors(self):
        return self.__authors
    
    @authors.setter
    def authors(self, value: str):
        # self.__authors = re.sub(self.CLEANR, '', value)#.replace(',', ', ').strip()
        s = re.sub(self.CLEANR, '', value)
        s = re.sub(self.CLEANTABS, ',', s).replace(',', ', ')
        s = re.sub(self.CLEANDOUBLEWS, ' ', s).strip()
        self.__authors = s
    
    @property
    def owner(self):
        return self.__owner
    
    @owner.setter
    def owner(self, value: str):
        s = re.sub(self.CLEANR, '', value)
        s = re.sub(self.CLEANTABS, ',', s).replace(',', ', ')
        s = re.sub(self.CLEANDOUBLEWS, ' ', s).strip(' ,')
        self.__owner = s