"""Космический утиль: аркада на PyGame. Python 3.11+."""
from __future__ import annotations

import argparse
from array import array
from dataclasses import dataclass
import json
import os
from pathlib import Path
import random
import sys

import pygame

W, H, SCALE, FPS = 480, 360, 2, 60
INK = '#0b111e'
PANEL = '#172535'
EDGE = '#3d5360'
WHITE = '#e1e3cc'
MUTED = '#8b9b9b'
CYAN = '#7cc2ba'
ORANGE = '#e3a15b'
RED = '#d16a64'


def records_file():
    root = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).parent
    return root / 'records.json'


def read_records(path):
    try:
        if path.stat().st_size > 1_000_000:
            return []
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, list):
            return []
        data = [dict(name=r['name'][:16], score=r['score']) for r in data
                if isinstance(r, dict) and isinstance(r.get('name'), str)
                and type(r.get('score')) is int and r['score'] >= 0]
        return sorted(data, key=lambda r: r['score'], reverse=True)[:10]
    except (OSError, ValueError, TypeError):
        return []


def write_record(path, name, score):
    data = read_records(path)
    data.append({'name': name.strip()[:16] or 'Пилот', 'score': score})
    data.sort(key=lambda r: r['score'], reverse=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data[:10], ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temp, path)
    return data[:10]


def sprite(rows, colors, pixel=1):
    """Спрайт из пиксельной карты; точки остаются прозрачными."""
    surface = pygame.Surface((len(rows[0])*pixel, len(rows)*pixel), pygame.SRCALPHA)
    for y, row in enumerate(rows):
        for x, char in enumerate(row):
            if char in colors:
                pygame.draw.rect(surface, colors[char], (x*pixel, y*pixel, pixel, pixel))
    return surface


def create_sprites():
    palette = {'o': ORANGE, 'w': WHITE, 'g': EDGE, 'd': PANEL,
               'c': CYAN, 'r': RED, 'x': '#763e46'}
    crate = sprite([
        '..gggggggggg..', '..gwwwwwwwwg..', '..gwggggggwg..', '..gwgoooogwg..',
        '..gwgoggogwg..', '..gwgoggogwg..', '..gwgoooogwg..', '..gwggggggwg..',
        '..gwwwwwwwwg..', '..gggggggggg..', '....gg..gg....'], palette)
    board = sprite([
        '...cccccccc...', '...cddddddc...', '.ggcwcwcwdcgg.', '...cddddddc...',
        '.ggcwcwcwdcgg.', '...cddddddc...', '.ggcwcwcwdcgg.', '...cccccccc...',
        '.....g..g.....', '.....g..g.....'], palette)
    mine = sprite([
        '......rr......', '......xx......', '..r...xx...r..', '...rxxxxxxr...',
        '...xxxxxxxx...', '..xxxrrrrxxx..', 'rxxxxrwwrxxxxr', 'rxxxxrwwrxxxxr',
        '..xxxrrrrxxx..', '...xxxxxxxx...', '...rxxxxxxr...', '..r...xx...r..',
        '......xx......', '......rr......'], palette)
    ship = sprite([
        '......g......................g......', '......w......................w......',
        '......w......................w......', '.....gwg....................gwg.....',
        '.....gwg....................gwg.....', '.....gwggggggggggggggggggggggwg.....',
        '.....gwwwwwwwwwwwwwwwwwwwwwwwwg.....', '...gggwwggggggggggggggggggggwwggg...',
        '..gwwwgwgccgccgccgccgccgccggwgwwwg..', '.gwwwwggggggggggggggggggggggggwwwwg.',
        '.gwggwg..gooog........gooog..gwggwg.', '.gggggg..ggggg........ggggg..gggggg.',
        '..g..g........................g..g..'], palette)
    return {'crate': pygame.transform.scale(crate,(20,20)),
            'board': pygame.transform.scale(board,(20,20)),
            'mine': pygame.transform.scale(mine,(20,20)),
            'ship': pygame.transform.scale(ship,(54,20))}


def make_sound(frequency, duration):
    settings=pygame.mixer.get_init()
    if not settings or settings[1] != -16: return None
    rate, _, channels=settings
    samples=array('h')
    for i in range(int(rate*duration)):
        t=i/rate
        envelope=min(1,t/.003)*(1-t/duration)**2
        wave=1 if (t*frequency)%1<.5 else -1
        value=int(2400*envelope*wave)
        samples.extend([value]*channels)
    return pygame.mixer.Sound(buffer=samples.tobytes())


@dataclass
class Item:
    x: float
    y: float
    kind: str
    speed: float = 1.0
    age: float = 0.0

    @property
    def rect(self):
        return pygame.Rect(round(self.x), round(self.y), 20, 20)


class Game:
    def __init__(self, path=None, seed=None):
        pygame.init()
        pygame.display.set_caption('Космический утиль')
        self.window = pygame.display.set_mode((W*SCALE, H*SCALE))
        self.canvas = pygame.Surface((W, H))
        self.clock = pygame.time.Clock()
        self.fonts = {n: pygame.font.SysFont('consolas,dejavusansmono,couriernew', n, bold=True)
                      for n in [10, 11, 12, 14, 16, 20, 26, 34, 42]}
        self.images = create_sprites()
        self.sounds={False:make_sound(740,.065),True:make_sound(125,.18)}
        self.muted=False
        pygame.display.set_icon(pygame.transform.scale(self.images['crate'], (32,32)))
        self.path = Path(path) if path else records_file()
        self.records = read_records(self.path)
        self.rng = random.Random(seed)
        stars = random.Random(28)
        self.stars = [(stars.randrange(W), stars.randrange(H), stars.choice([1,1,1,2]))
                      for _ in range(65)]
        self.running, self.state, self.selected = True, 'menu', 0
        self.buttons = []
        self.reset()

    def reset(self):
        self.score, self.lives = 0, 3
        self.ship = pygame.Rect(W//2-27, 300, 54, 20)
        self.ship_x = float(self.ship.x)
        self.items, self.particles, self.popups = [], [], []
        self.spawn_timer = .25
        self.elapsed, self.flash, self.shake = 0.0, 0.0, 0.0
        self.name, self.error = '', ''
        self.best_at_start = self.records[0]['score'] if self.records else 0

    @property
    def level(self):
        return 1+self.score//10

    def set_state(self, state):
        self.state, self.selected, self.buttons = state, 0, []
        if state == 'result':
            pygame.key.start_text_input()
            pygame.key.set_text_input_rect(pygame.Rect(120*SCALE, 200*SCALE, 240*SCALE, 24*SCALE))
        else:
            pygame.key.stop_text_input()

    def start(self):
        self.reset()
        self.set_state('play')

    def action(self, action):
        if action == 'start': self.start()
        elif action == 'quit': self.running = False
        elif action == 'resume': self.set_state('play')
        elif action == 'save':
            try:
                self.records = write_record(self.path, self.name, self.score)
            except OSError:
                self.error = 'Нет доступа к records.json'
                return
            self.set_state('records')
        else:
            if action == 'records': self.records = read_records(self.path)
            self.set_state(action)

    def handle(self, event):
        if event.type == pygame.QUIT:
            self.running = False
            return
        if event.type == pygame.TEXTINPUT and self.state == 'result':
            self.name += ''.join(c for c in event.text if c.isprintable())[:16-len(self.name)]
        if event.type == pygame.MOUSEMOTION:
            pos = (event.pos[0]//SCALE, event.pos[1]//SCALE)
            if self.state == 'play':
                self.ship_x = max(6, min(W-self.ship.width-6, pos[0]-self.ship.width//2))
                self.ship.x = round(self.ship_x)
            else:
                for i, (rect, _) in enumerate(self.buttons):
                    if rect.collidepoint(pos): self.selected = i
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = (event.pos[0]//SCALE, event.pos[1]//SCALE)
            for rect, action in self.buttons:
                if rect.collidepoint(pos):
                    self.action(action)
                    return
        if event.type != pygame.KEYDOWN: return
        if event.key == pygame.K_m:
            self.muted=not self.muted
            return
        if event.key == pygame.K_ESCAPE:
            if self.state == 'play': self.set_state('pause')
            elif self.state == 'pause': self.set_state('play')
            elif self.state != 'menu': self.set_state('menu')
            else: self.running = False
            return
        if event.key == pygame.K_SPACE and self.state in ['play','pause']:
            self.set_state('pause' if self.state == 'play' else 'play')
            return
        if self.state == 'result' and event.key == pygame.K_BACKSPACE:
            self.name = self.name[:-1]
        if self.state != 'play' and self.buttons:
            if event.key in [pygame.K_DOWN, pygame.K_TAB]: self.selected = (self.selected+1)%len(self.buttons)
            elif event.key == pygame.K_UP: self.selected = (self.selected-1)%len(self.buttons)
            elif event.key in [pygame.K_RETURN, pygame.K_KP_ENTER]:
                self.action(self.buttons[self.selected][1])

    def burst(self, x, y, harmful):
        if not self.muted and self.sounds[harmful]: self.sounds[harmful].play()
        for _ in range(10 if harmful else 6):
            self.particles.append([float(x), float(y), self.rng.uniform(-45,45),
                                   self.rng.uniform(-65,-15), .4, RED if harmful else CYAN])
        self.popups.append([float(x), float(y)-10, .65, '-1' if harmful else '+1',
                            RED if harmful else WHITE])

    def update(self, dt, movement=None):
        if self.state != 'play': return
        self.elapsed += dt
        self.flash = max(0, self.flash-dt)
        self.shake = max(0, self.shake-dt)
        if movement is None:
            keys = pygame.key.get_pressed()
            movement = int(keys[pygame.K_RIGHT] or keys[pygame.K_d])-int(keys[pygame.K_LEFT] or keys[pygame.K_a])
        self.ship_x = max(6, min(W-self.ship.width-6, self.ship_x+movement*250*dt))
        self.ship.x = round(self.ship_x)
        self.spawn_timer -= dt
        if self.spawn_timer <= 0:
            kind = self.rng.choices(['crate','board','mine'],[.40,.38,.22])[0]
            self.items.append(Item(self.rng.randint(10,W-30),38,kind,self.rng.uniform(.9,1.1)))
            self.spawn_timer = max(.26,.65-(self.level-1)*.035)
        speed = 93+(self.level-1)*14
        for item in self.items[:]:
            previous=item.rect
            item.age += dt
            item.y += speed*item.speed*dt
            if previous.union(item.rect).colliderect(self.ship):
                self.items.remove(item)
                harmful = item.kind == 'mine'
                self.burst(item.rect.centerx,self.ship.y,harmful)
                if harmful:
                    self.lives -= 1
                    self.flash, self.shake = .3, .15
                    if self.lives == 0:
                        self.set_state('result')
                        break
                else:
                    self.score += 1
                    if self.score % 10 == 0:
                        self.popups.append([W/2,135,.95,f'СЕКТОР {self.level}',ORANGE])
            elif item.y > 334:
                self.items.remove(item)
        for p in self.particles[:]:
            p[0] += p[2]*dt; p[1] += p[3]*dt; p[3] += 150*dt; p[4] -= dt
            if p[4] <= 0: self.particles.remove(p)
        for p in self.popups[:]:
            p[1] -= 20*dt; p[2] -= dt
            if p[2] <= 0: self.popups.remove(p)

    def text(self, value, x, y, size=12, color=WHITE, center=False):
        image = self.fonts[size].render(str(value), False, color)
        rect = image.get_rect(midtop=(x,y)) if center else image.get_rect(topleft=(x,y))
        self.canvas.blit(image, rect)

    def background(self, animated=False):
        self.canvas.fill(INK)
        scroll = self.elapsed*9 if animated else 0
        for x,y,size in self.stars:
            color = MUTED if size == 1 else WHITE
            pygame.draw.rect(self.canvas,color,(x,int((y+scroll*size)%H),size,1))
        # Далёкий разбитый спутник: часть игрового мира, а не рамка интерфейса.
        pygame.draw.lines(self.canvas, PANEL, False, [(369,78),(385,85),(379,105),(363,99),(369,78)], 4)
        for x,y in [(341,69),(392,100)]:
            pygame.draw.polygon(self.canvas,PANEL,[(x,y),(x+18,y+6),(x+11,y+23),(x-7,y+16)])
        pygame.draw.line(self.canvas,EDGE,(372,91),(388,61),1)
        pygame.draw.line(self.canvas,PANEL,(30,333),(450,333),1)
        for x in range(35,455,16): pygame.draw.line(self.canvas,PANEL,(x,335),(x-8,342),2)

    def heading(self, small, title):
        self.text(small,28,21,10,MUTED)
        self.text(title,28,43,26)
        pygame.draw.line(self.canvas,EDGE,(28,80),(452,80))

    def button(self, label, y, action, x=30, width=220):
        rect = pygame.Rect(x,y,width,25)
        selected = len(self.buttons) == self.selected
        if selected:
            pygame.draw.rect(self.canvas,WHITE,rect)
            self.text('>',x+8,y+4,14,INK)
        self.text(label,x+25,y+4,14,INK if selected else MUTED)
        self.buttons.append((rect,action))

    def draw_game(self):
        self.background(True)
        pygame.draw.rect(self.canvas,INK,(0,0,W,34))
        pygame.draw.line(self.canvas,EDGE,(12,33),(468,33))
        self.text('ГРУЗ',16,6,10,MUTED)
        self.text(f'{self.score:03}',49,4,20)
        self.text(f'СЕКТОР {self.level:02}',189,9,12,ORANGE)
        self.text('КОРПУС',350,10,10,MUTED)
        for i in range(3):
            rect=pygame.Rect(403+i*20,9,14,15)
            pygame.draw.rect(self.canvas,CYAN if i<self.lives else PANEL,rect)
            pygame.draw.line(self.canvas,INK,(rect.x+3,rect.y+4),(rect.x+10,rect.y+4),2)
        for item in self.items:
            self.canvas.blit(self.images[item.kind],(round(item.x),round(item.y)))
            if item.kind=='mine' and int(item.age*5)%2 == 0:
                pygame.draw.rect(self.canvas,ORANGE,(int(item.x)+6,int(item.y)+6,2,2))
        if self.flash <= 0 or int(self.flash*40)%2 == 0:
            self.canvas.blit(self.images['ship'],self.ship.topleft)
        flame=3+int(self.elapsed*18)%3
        for x in [self.ship.x+16,self.ship.x+37]:
            pygame.draw.rect(self.canvas,ORANGE,(x,self.ship.bottom-1,2,flame))
        for x,y,_,_,_,color in self.particles:
            pygame.draw.rect(self.canvas,color,(int(x),int(y),2,2))
        for x,y,_,label,color in self.popups: self.text(label,int(x),int(y),12,color,True)
        self.text('A/D  /  СТРЕЛКИ  /  МЫШЬ',16,346,10,MUTED)
        self.text('ПРОБЕЛ: ПАУЗА',358,346,10,MUTED)

    def draw(self):
        self.buttons=[]
        if self.state in ['play','pause','result']: self.draw_game()
        else: self.background()
        if self.state=='menu':
            self.text('ОРБИТАЛЬНАЯ СЛУЖБА УТИЛИЗАЦИИ',30,29,10,MUTED)
            self.text('КОСМИЧЕСКИЙ',28,59,34)
            self.text('УТИЛЬ',28,92,42,ORANGE)
            self.text('Работа грязная. Космос большой.',30,148,11,MUTED)
            for i,(label,action) in enumerate([('Начать смену','start'),('Рекорды','records'),('Инструктаж','rules'),('Выход','quit')]):
                self.button(label,189+i*31,action)
            # Иллюстрация сборщика в масштабе: силуэт и груз открыты сверху.
            ship=pygame.transform.scale(self.images['ship'],(108,39))
            self.canvas.blit(ship,(326,247))
            self.canvas.blit(pygame.transform.scale(self.images['crate'],(28,22)),(366,198))
            self.text('БУКСИР УТ-03',337,301,10,MUTED)
            self.text('МЫШЬ ИЛИ ВВЕРХ/ВНИЗ + ENTER',30,346,10,MUTED)
        elif self.state=='rules':
            self.heading('ПЕРЕД ВЫХОДОМ НА ОРБИТУ','Инструктаж')
            for i,(kind,description) in enumerate([('crate','Контейнер: +1 груз'),('board','Плата: +1 груз'),('mine','Мина: -1 прочность')]):
                y=100+i*31
                self.canvas.blit(self.images[kind],(31,y))
                self.text(description,60,y,12,RED if kind=='mine' else WHITE)
            lines=['Отсек сборщика открыт сверху. Подставляй его под груз.',
                   'Корпус выдерживает три попадания мин.',
                   'Каждые 10 единиц груза растут скорость и частота.',
                   'Пропущенные предметы не штрафуются.',
                   'Стрелки / A,D / мышь - движение. Пробел - пауза.',
                   'Esc - назад / пауза. M - включить или выключить звук.']
            for i,line in enumerate(lines): self.text(line,30,202+i*15,11,MUTED)
            self.button('В главное меню',315,'menu')
        elif self.state=='records':
            self.heading('ЖУРНАЛ СЛУЖБЫ','Десятка сборщиков')
            self.text('МЕСТО  ПИЛОТ',30,92,10,MUTED)
            self.text('ГРУЗ',380,92,10,MUTED)
            if not self.records: self.text('Журнал пуст. Стань первым.',W//2,182,14,MUTED,True)
            for i,entry in enumerate(self.records):
                y=112+i*18
                self.text(f'{i+1:02}',31,y,12,ORANGE if i<3 else MUTED)
                self.text(entry['name'],82,y,12)
                self.text(f"{entry['score']:03}",382,y,12,CYAN)
            self.button('В главное меню',315,'menu')
        elif self.state in ['pause','result']:
            pygame.draw.rect(self.canvas,INK,(65,77,350,240))
            pygame.draw.line(self.canvas,ORANGE,(65,77),(415,77),2)
            pygame.draw.line(self.canvas,EDGE,(65,317),(415,317),1)
            if self.state=='pause':
                self.text('СВЯЗЬ ПРИОСТАНОВЛЕНА',W//2,101,10,MUTED,True)
                self.text('Пауза',W//2,133,34,WHITE,True)
                self.text('Груз на месте. Можно выдохнуть.',W//2,183,12,MUTED,True)
                self.button('Продолжить',230,'resume',100,280)
                self.button('В главное меню',268,'menu',100,280)
            else:
                self.text('КОРПУС ПОТЕРЯН / ГРУЗ УЧТЁН',W//2,91,10,RED,True)
                self.text('Смена окончена',W//2,112,26,WHITE,True)
                self.text(f'{self.score:03}',W//2,148,42,ORANGE,True)
                self.text(f'единиц груза / сектор {self.level}',W//2,190,11,MUTED,True)
                pygame.draw.rect(self.canvas,PANEL,(100,214,280,26))
                pygame.draw.line(self.canvas,CYAN,(100,240),(380,240))
                cursor='_' if pygame.time.get_ticks()%1000<500 else ''
                self.text((self.name or 'Имя пилота')+cursor,108,218,14,WHITE if self.name else MUTED)
                self.button('Записать в журнал',255,'save',100,280)
                self.button('В главное меню',285,'menu',100,280)
                if self.error: self.text(self.error,W//2,326,11,RED,True)
        frame=pygame.transform.scale(self.canvas,(W*SCALE,H*SCALE))
        self.window.fill(INK)
        offset=(0,0)
        if self.state=='play' and self.shake>0:
            # Визуальная тряска не расходует RNG игровой механики.
            offset=(2 if int(self.shake*80)%2 else -2,0)
        self.window.blit(frame,offset)

    def run(self,frames=None,screenshot=None,demo=False):
        if demo:
            self.start();self.score=23;self.elapsed=5
            self.items=[Item(83,100,'crate'),Item(179,185,'board'),Item(319,245,'mine'),
                        Item(382,131,'crate'),Item(245,74,'mine'),Item(53,263,'board')]
        count=0
        while self.running:
            dt=min(self.clock.tick(FPS)/1000,.05)
            self.draw()
            for event in pygame.event.get(): self.handle(event)
            self.update(dt)
            self.draw()
            pygame.display.flip()
            count+=1
            if frames is not None and count>=frames: break
        if screenshot:
            Path(screenshot).parent.mkdir(parents=True,exist_ok=True)
            pygame.image.save(self.window,screenshot)
        pygame.quit()


def main():
    parser=argparse.ArgumentParser(description='Космический утиль')
    parser.add_argument('--demo',action='store_true')
    parser.add_argument('--frames',type=int)
    parser.add_argument('--screenshot')
    parser.add_argument('--records',type=Path)
    args=parser.parse_args()
    Game(args.records).run(args.frames,args.screenshot,args.demo)


if __name__=='__main__':
    main()
