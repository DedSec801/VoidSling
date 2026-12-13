import math, random, sys
sys.path[:0]=["tests/stub","."]
import pygame, game
from pygame import Vector2 as V
game.record_paths=lambda:["voidsling_test_record.json"]
g=game.Game(); g.update(1/60)
def ev(t,**k): g.handle_event(pygame.event.Event(t,**k))
ev(pygame.KEYDOWN,scancode=40)
w=g.world
# 1) every mod / wave 1..16, all kinds spawn, run, draw
random.seed(5)
seen_mods=set(); kinds=set()
for wave in range(1,17):
    for mod in list(game.MODS):
        w.wave=wave-1; w.mod="normal"; w.last_mod="x"
        w.next_wave(); w.mod=mod; w.build_queue(); w.new_pillars()
        if mod=="gravity":
            for z in list(w.zones): pass
        w.wave_banner=0; w.spawn_timer=0
        w.upgrades={k:(2 if wave%2 else 0) for k in game.UPGRADES}
        w.upgrades["repair"]=0
        w.player.hp=100
        for f in range(240):
            w.player.hp=100
            w.update(1/60,V(random.choice((-1,0,1)),random.choice((-1,0,1))),w.player.pos+game.from_angle(f*0.05,300),f%80<50)
            if f%40==0: g.camera=w.player.pos-V(game.W/2,game.H/2); g.draw()
            assert math.isfinite(w.player.pos.x)
        kinds|={e.kind for e in w.enemies}
        seen_mods.add(mod)
print("kinds seen",sorted(kinds),"mods",len(seen_mods))
# 2) each zone kind drawn & applied
for k in game.Zone.KINDS:
    w.zones=[]; w.spawn_zone(k); z=w.zones[0]; z.pos=V(w.player.pos)+V(200,0); z.age=2
    for f in range(120): w.update(1/60,V(0,0),w.player.pos,False)
    g.draw(); print("zone",k,"ok")
# 3) overheat
w.asteroids=[]; v=game.Asteroid(w.player.pos+V(300,0),"volatile"); w.asteroids.append(v)
w.player.hp=100
for f in range(60*6):
    w.player.hp=100; w.update(1/60,V(0,0),w.player.pos+V(200,0),True)
print("overheat exploded:",v.dead, "held:",w.held)
# 4) interception + snipe disrupt
w.enemies=[]; w.bullets=[]; w.asteroids=[]; w.pillars=[]; w.game_over=False
r=game.Asteroid(w.player.pos+V(250,0),"small"); w.asteroids.append(r)
w.bullets.append(game.Bullet(w.player.pos+V(600,0),V(-600,0),12,False,3))
s=game.Enemy(w.player.pos+V(450,0),"sniper",3); s.warp=0; w.enemies.append(s)
n0=w.score
for f in range(200):
    w.player.hp=100; w.update(1/60,V(0,0),w.player.pos+V(250,0),True)
    if f==50: s.aim_time=1.0; s.aim_angle=math.pi
print("score gained",w.score-n0,"feed",[x[0] for x in w.feed])
# 5) restart + wave change
for i in range(3):
    g.start_game(); w=g.world
    for _ in range(600): g.update(1/60)
    w.wave_cleared=True; g.update(1/60); assert g.state=="upgrade", g.state
    g.draw(); ev(pygame.KEYDOWN,scancode=30); g.update(1/60); g.state_time=1; ev(pygame.KEYDOWN,scancode=30); assert g.state=="play",g.state
print("ok")
