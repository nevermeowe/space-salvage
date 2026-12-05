"""Проверки логики с SDL dummy; пользовательские рекорды не изменяются."""
import os
os.environ['SDL_VIDEODRIVER']='dummy'
os.environ['SDL_AUDIODRIVER']='dummy'
import json
from pathlib import Path
import tempfile
import unittest
import pygame
from game import Game,Item,read_records,write_record,SCALE,W


class GameTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'records.json'
        self.game=Game(self.path,seed=3)

    def tearDown(self):
        pygame.quit()
        self.temp.cleanup()

    def catch(self,kind):
        self.game.items=[Item(self.game.ship.x,self.game.ship.y,kind)]
        self.game.spawn_timer=100
        self.game.update(0)

    def test_menu_keyboard_and_mouse(self):
        g=self.game;g.draw()
        self.assertEqual(len(g.buttons),4)
        g.handle(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_DOWN))
        g.handle(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_RETURN))
        self.assertEqual(g.state,'records')
        g.set_state('menu');g.draw()
        rect,_=g.buttons[0]
        g.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN,button=1,
             pos=(rect.centerx*SCALE,rect.centery*SCALE)))
        self.assertEqual(g.state,'play')

    def test_catches_and_level(self):
        g=self.game;g.start()
        self.catch('crate');self.catch('board')
        self.assertEqual((g.score,g.lives),(2,3))
        g.score=9;self.catch('board')
        self.assertEqual((g.score,g.level),(10,2))

    def test_three_mines_end_game(self):
        g=self.game;g.start()
        for _ in range(3):self.catch('mine')
        self.assertEqual((g.lives,g.state),(0,'result'))

    def test_pause_freezes_world(self):
        g=self.game;g.start();g.spawn_timer=5
        g.items=[Item(10,100,'crate')]
        g.handle(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_SPACE))
        g.update(.05,movement=1)
        self.assertEqual((g.items[0].y,g.elapsed,g.spawn_timer),(100,0,5))
        g.handle(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_SPACE))
        self.assertEqual(g.state,'play')

    def test_keyboard_and_mouse_bounds(self):
        g=self.game;g.start()
        g.update(10,movement=-1);self.assertGreaterEqual(g.ship.left,0)
        g.update(10,movement=1);self.assertLessEqual(g.ship.right,W)
        g.handle(pygame.event.Event(pygame.MOUSEMOTION,pos=(-900,10)))
        self.assertGreaterEqual(g.ship.left,0)
        g.handle(pygame.event.Event(pygame.MOUSEMOTION,pos=(9000,10)))
        self.assertLessEqual(g.ship.right,W)

    def test_swept_rect_collision(self):
        g=self.game;g.start();g.spawn_timer=100
        g.items=[Item(g.ship.x,g.ship.y-30,'crate')]
        g.update(.5,movement=0)
        self.assertEqual(g.score,1)

    def test_missing_items_no_penalty(self):
        g=self.game;g.start();g.spawn_timer=100
        g.items=[Item(0,350,'crate'),Item(0,350,'mine')]
        g.update(0)
        self.assertEqual((g.score,g.lives,len(g.items)),(0,3,0))

    def test_name_and_save(self):
        g=self.game;g.start();g.score=12;g.set_state('result');g.draw()
        g.handle(pygame.event.Event(pygame.TEXTINPUT,text='Екатерина'))
        g.handle(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_RETURN))
        self.assertEqual(g.state,'records')
        self.assertEqual(read_records(self.path),[{'name':'Екатерина','score':12}])

    def test_json_top10_and_validation(self):
        for score in range(20):write_record(self.path,'Пилот',score)
        data=read_records(self.path)
        self.assertEqual([x['score'] for x in data],list(range(19,9,-1)))
        self.path.write_text('{broken',encoding='utf-8')
        self.assertEqual(read_records(self.path),[])
        self.path.write_text(json.dumps([{'name':'bad','score':True},{'name':'bad','score':-1}]))
        self.assertEqual(read_records(self.path),[])
        write_record(self.path,' ',4)
        self.assertEqual(read_records(self.path)[0]['name'],'Пилот')

    def test_save_error_keeps_result(self):
        g=self.game;g.path=Path(self.temp.name)  # Запись поверх каталога запрещена.
        g.set_state('result');g.action('save')
        self.assertEqual(g.state,'result');self.assertTrue(g.error)

    def test_render_states_and_restart(self):
        g=self.game
        for state in ['menu','rules','records','play','pause','result']:
            g.set_state(state);g.draw()
        g.score=90;g.lives=0;g.start()
        self.assertEqual((g.score,g.lives,g.level,g.state),(0,3,1,'play'))


if __name__=='__main__':
    unittest.main(verbosity=2)
