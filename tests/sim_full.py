import math, random, sys, collections
sys.path[:0]=["tests/stub","."]
import pygame, game
from pygame import Vector2 as V
game.record_paths=lambda:["voidsling_test_record.json"]
g=game.Game()
print("sounds:",len(g.sound.sounds))
def ev(t,**k): g.handle_event(pygame.event.Event(t,**k))
def shot(n): g.draw(); g.present(); g.canvas.img.save("tests/out_%s.png"%n)
g.update(1/60); shot("menu")
ev(pygame.KEYDOWN,scancode=40); assert g.state=="play"

def bot(frames, god, shoot_at=None):
    states=collections.Counter()
    for f in range(frames):
        w=g.world
        if g.state=="upgrade":
            for _ in range(40): g.update(1/60)
            ev(pygame.KEYDOWN,scancode=30+random.randrange(len(g.choices))); assert g.state=="play"; continue
        if g.state!="play": break
        p=w.player
        if god: p.hp=p.max_hp
        live=[e for e in w.enemies if e.warp<=0]
        rocks=sorted(w.asteroids,key=lambda a:a.pos.distance_squared_to(p.pos))
        cyc=f%70
        g.lmb=cyc<55
        if w.held and live:
            t=min(live,key=lambda e:e.pos.distance_squared_to(p.pos))
            base=math.atan2(t.pos.y-p.pos.y,t.pos.x-p.pos.x)
            aim=p.pos+game.from_angle(base-(55-cyc)*0.11,200)
        else: aim=rocks[0].pos
        g.mouse=aim-g.camera
        goal=rocks[0].pos if rocks[0].pos.distance_to(p.pos)>w.beam_range*0.8 else p.pos+game.from_angle(f*0.02,100)
        d=goal-p.pos
        g.keys={c for c,on in ((7,d.x>30),(4,d.x<-30),(22,d.y>30),(26,d.y<-30)) if on}
        if f%140==0: ev(pygame.KEYDOWN,scancode=44); g.keys.discard(44)
        g.update(1/60)
        assert all(math.isfinite(a.pos.x) and math.isfinite(a.vel.x) for a in w.asteroids)
        if f%6==0: g.draw()
        if shoot_at and f in shoot_at: shot("play%d"%f)
    return g.world

random.seed(1)
w=bot(9000,True,{200,1500,5000})
print("god run: wave",w.wave,"score",w.score,"upgrades",{k:v for k,v in w.upgrades.items() if v},"state",g.state)

# every upgrade at max, high wave
for k in ("range","chain","nova","turret","slowmo"):
    while w.upgrades[k]<game.UPGRADES[k][3]: w.apply_upgrade(k)
if g.state!="play": g.set_state("play")
w.wave=11; w.next_wave(); w=bot(2500,True,{900}); print("stress: wave",w.wave,"score",w.score)
print("roll when maxed:",w.roll_upgrades())
# screens
if g.state=="upgrade": shot("up")
else:
    g.choices=["range","chain","turret"]; g.set_state("upgrade"); g.state_time=1; shot("up")
g.set_state("play"); ev(pygame.KEYDOWN,scancode=41); assert g.state=="pause"; shot("pause")
ev(pygame.KEYDOWN,scancode=41); assert g.state=="play"
# death + record
w.player.invuln=0; w.player.dash_time=0; w.hurt_player(9999); g.update(1/60); assert g.state=="gameover"
for _ in range(80): g.update(1/60)
shot("over"); print("record:",open("voidsling_test_record.json").read())
ev(pygame.KEYDOWN,scancode=40); assert g.state=="play" and g.world.score==0
# natural play without god mode
for seed in range(3):
    random.seed(seed); g.start_game(); w=bot(6000,False); print("mortal bot: wave",w.wave,"hp",int(w.player.hp),"score",w.score)
