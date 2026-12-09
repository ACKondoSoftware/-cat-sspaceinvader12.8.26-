#!/usr/bin/env python3
"""cat's space invaders 0.1

Single file, no asset files: sprites are drawn from bitmap strings and every
sound is synthesized at startup. Requires pygame-ce:  pip install pygame-ce
"""
import array
import math
import random

import pygame

WIDTH, HEIGHT = 600, 400
FPS = 60
TITLE = "mr.kondo's space invader game 0.1"
PIXEL = 2

BLACK = (0, 0, 0)
GREEN = (0, 255, 120)
CYAN = (90, 220, 255)
YELLOW = (255, 220, 80)
RED = (255, 90, 90)
WHITE = (240, 240, 240)
GREY = (120, 120, 120)

# ---- bitmaps (X = lit pixel); two animation frames per alien ----------------
SQUID = (
    ["...XX...", "..XXXX..", ".XXXXXX.", "XX.XX.XX",
     "XXXXXXXX", "..X..X..", ".X.XX.X.", "X.X..X.X"],
    ["...XX...", "..XXXX..", ".XXXXXX.", "XX.XX.XX",
     "XXXXXXXX", ".X....X.", "X......X", ".X....X."],
)
CRAB = (
    ["..X.....X..", "...X...X...", "..XXXXXXX..", ".XX.XXX.XX.",
     "XXXXXXXXXXX", "X.XXXXXXX.X", "X.X.....X.X", "...XX.XX..."],
    ["..X.....X..", "X..X...X..X", "X.XXXXXXX.X", "XXX.XXX.XXX",
     "XXXXXXXXXXX", ".XXXXXXXXX.", "..X.....X..", ".X.......X."],
)
OCTO = (
    ["....XXXX....", "..XXXXXXXX..", ".XXXXXXXXXX.", "XXX..XX..XXX",
     "XXXXXXXXXXXX", "...XX..XX...", "..XX.XX.XX..", ".XX..XX..XX."],
    ["....XXXX....", "..XXXXXXXX..", ".XXXXXXXXXX.", "XXX..XX..XXX",
     "XXXXXXXXXXXX", "..XX....XX..", ".XX.XX.XX.XX", "X..X....X..X"],
)
SHIP = [
    "......X......", ".....XXX.....", ".....XXX.....", ".XXXXXXXXXXX.",
    "XXXXXXXXXXXXX", "XXXXXXXXXXXXX", "XXXXXXXXXXXXX", "XXXXXXXXXXXXX",
]

# (frames, points, colour): row 0 squids, rows 1-2 crabs, rows 3-4 octopuses
KINDS = (
    (SQUID, 30, CYAN),
    (CRAB, 20, GREEN),
    (OCTO, 10, YELLOW),
)

COLS, ROWS = 11, 5
COLW, ROWH = 30, 24
STEP_X, DROP_Y = 10, 10
FORM_Y = 60
SHIP_Y = HEIGHT - 44
GROUND_Y = HEIGHT - 28
BARRIER_Y = 300


def build_sprite(rows, colour):
    w, h = len(rows[0]), len(rows)
    surf = pygame.Surface((w * PIXEL, h * PIXEL))
    surf.fill(BLACK)
    surf.set_colorkey(BLACK)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch == "X":
                surf.fill(colour, (x * PIXEL, y * PIXEL, PIXEL, PIXEL))
    return surf


def make_barriers():
    cells = []
    for i in range(4):
        x0 = 75 + i * 150 - 22
        for row in range(8):
            for col in range(11):
                if row >= 5 and 3 <= col <= 7:
                    continue  # the arch notch
                cells.append(pygame.Rect(x0 + col * 4, BARRIER_Y + row * 4, 4, 4))
    return cells


class Sfx:
    """Synthesized sound effects. Falls back to silence if no mixer exists."""

    def __init__(self):
        self.ok = False
        self.rate = 22050
        self.channels = 1
        self.sounds = {}
        self.march_notes = []
        self.mi = 0
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(frequency=22050, size=-16, channels=1)
            info = pygame.mixer.get_init()
        except pygame.error:
            return
        if info is None:
            return
        self.rate, _, self.channels = info
        self.ok = True
        self.sounds["shoot"] = self._sound(self._tone(1400, 300, 0.12, 0.2))  # pew
        self.sounds["boom"] = self._sound(self._noise(0.25, 0.3))
        self.sounds["boop"] = self._sound(self._tone(220, 660, 0.08, 0.25))  # alien down
        self.sounds["beep"] = self._sound(self._tone(880, 880, 0.12, 0.2))   # start/menu
        self.sounds["hit"] = self._sound(self._tone(520, 60, 0.5, 0.3))      # ship hit
        self.march_notes = [self._sound(self._tone(f, f, 0.09, 0.2))
                            for f in (98, 87, 78, 73)]

    def _tone(self, f0, f1, dur, vol):
        n = max(1, int(self.rate * dur))
        out = []
        phase = 0.0
        for i in range(n):
            t = i / n
            phase += (f0 + (f1 - f0) * t) / self.rate
            wave = 1.0 if (phase % 1.0) < 0.5 else -1.0
            out.append(int(32767 * vol * (1 - t) * wave))
        return out

    def _noise(self, dur, vol):
        n = max(1, int(self.rate * dur))
        return [int(32767 * vol * (1 - i / n) * random.uniform(-1, 1))
                for i in range(n)]

    def _sound(self, samples):
        data = array.array("h", samples)
        if self.channels == 2:
            stereo = array.array("h", [0]) * (2 * len(data))
            stereo[0::2] = data
            stereo[1::2] = data
            data = stereo
        return pygame.mixer.Sound(buffer=data.tobytes())

    def play(self, name):
        if self.ok:
            self.sounds[name].play()

    def march(self):
        if self.ok and self.march_notes:
            self.march_notes[self.mi].play()
            self.mi = (self.mi + 1) % len(self.march_notes)


class Alien:
    __slots__ = ("kind", "row", "col", "alive")

    def __init__(self, kind, row, col):
        self.kind, self.row, self.col, self.alive = kind, row, col, True


class Game:
    def __init__(self, screen, sfx):
        self.screen = screen
        self.sfx = sfx
        self.font = pygame.font.Font(None, 26)
        self.small = pygame.font.Font(None, 22)
        self.big = pygame.font.Font(None, 64)
        self.kinds = []
        for (fa, fb), points, colour in KINDS:
            frames = (build_sprite(fa, colour), build_sprite(fb, colour))
            self.kinds.append((frames, points, colour))
        self.kind_size = [frames[0].get_size() for frames, _, _ in self.kinds]
        self.ship = build_sprite(SHIP, WHITE)
        self.high = 0
        self.state = "title"
        self.paused = False
        self.particles = []
        self.new_game()

    # -- setup -----------------------------------------------------------------
    def new_game(self):
        self.score = 0
        self.lives = 3
        self.level = 1
        self.start_wave()

    def start_wave(self):
        self.player_x = WIDTH / 2
        self.shot = None
        self.bombs = []
        self.particles = []
        self.barriers = make_barriers()
        self.aliens = [Alien(0 if r == 0 else (1 if r < 3 else 2), r, c)
                       for r in range(ROWS) for c in range(COLS)]
        self.total = len(self.aliens)
        self.fx, self.fy = 40.0, float(FORM_Y)
        self.dir = 1
        self.march_timer = 0
        self.step_count = 0
        self.fire_timer = 0
        self.clear_timer = 0
        self.dying = 0

    def alien_rect(self, a):
        w, h = self.kind_size[a.kind]
        return pygame.Rect(int(self.fx + a.col * COLW + (COLW - w) // 2),
                           int(self.fy + a.row * ROWH), w, h)

    # -- per-frame update --------------------------------------------------------
    def update(self):
        self.update_particles()
        if self.state != "play" or self.paused:
            return
        if self.dying:
            self.dying -= 1
            if self.dying == 0:
                if self.lives <= 0:
                    self.high = max(self.high, self.score)
                    self.state = "over"
                else:
                    self.shot = None
                    self.bombs = []
            return
        if self.clear_timer:
            self.clear_timer -= 1
            if self.clear_timer == 0:
                self.level += 1
                self.start_wave()
            return
        self.move_player()
        self.move_shot()
        self.move_aliens()
        self.fire_bombs()
        self.move_bombs()

    def update_particles(self):
        alive = []
        for p in self.particles:
            p[0] += p[2]
            p[1] += p[3]
            p[4] -= 1
            if p[4] > 0:
                alive.append(p)
        self.particles = alive

    def spawn_boom(self, pos, colour, n=14):
        x, y = pos
        for _ in range(n):
            ang = random.uniform(0, math.tau)
            spd = random.uniform(0.6, 2.4)
            self.particles.append([float(x), float(y), math.cos(ang) * spd,
                                   math.sin(ang) * spd,
                                   random.randint(14, 28), colour])

    def move_player(self):
        keys = pygame.key.get_pressed()
        right = keys[pygame.K_RIGHT] or keys[pygame.K_d]
        left = keys[pygame.K_LEFT] or keys[pygame.K_a]
        dx = int(bool(right)) - int(bool(left))
        self.player_x = min(WIDTH - 14, max(14, self.player_x + dx * 3))

    def move_shot(self):
        if self.shot is None:
            return
        self.shot.y -= 8
        if self.shot.bottom < 20:
            self.shot = None
            return
        for a in self.aliens:
            if not a.alive:
                continue
            rect = self.alien_rect(a)
            if rect.colliderect(self.shot):
                a.alive = False
                points, colour = self.kinds[a.kind][1], self.kinds[a.kind][2]
                self.score += points
                self.spawn_boom(rect.center, colour)
                self.sfx.play("boop")
                self.sfx.play("boom")
                self.shot = None
                return
        if self.hit_barrier(self.shot):
            self.shot = None

    def hit_barrier(self, rect):
        if not any(b.colliderect(rect) for b in self.barriers):
            return False
        cx, cy = rect.center
        # carve a small crater: drop cells within 12px of the impact
        self.barriers = [b for b in self.barriers
                         if (b.centerx - cx) ** 2 + (b.centery - cy) ** 2 > 144]
        self.spawn_boom((cx, cy), GREEN, 6)
        return True

    def move_aliens(self):
        alive = [a for a in self.aliens if a.alive]
        if not alive:
            if not self.clear_timer:
                self.clear_timer = 90
            return
        self.march_timer += 1
        pace = 2 + 10 * len(alive) / self.total
        interval = max(2, int(pace * 0.85 ** (self.level - 1)))
        if self.march_timer < interval:
            return
        self.march_timer = 0
        self.step_count += 1
        self.sfx.march()

        rects = [self.alien_rect(a) for a in alive]
        left = min(r.left for r in rects)
        right = max(r.right for r in rects)
        if ((self.dir > 0 and right + STEP_X > WIDTH - 10)
                or (self.dir < 0 and left - STEP_X < 10)):
            self.dir = -self.dir
            self.fy += DROP_Y
        else:
            self.fx += self.dir * STEP_X

        rects = [self.alien_rect(a) for a in alive]
        bottom = max(r.bottom for r in rects)
        if bottom >= SHIP_Y:
            self.die(self.lives)  # invaders reached the ship: game over
            return
        if bottom >= BARRIER_Y:
            # invaders chew through whatever barrier they touch
            self.barriers = [b for b in self.barriers
                             if not any(b.colliderect(r) for r in rects)]

    def fire_bombs(self):
        self.fire_timer += 1
        if self.fire_timer < max(18, 60 - 5 * self.level):
            return
        self.fire_timer = 0
        if len(self.bombs) >= 2 + min(self.level, 3):
            return
        bottoms = {}
        for a in self.aliens:
            if a.alive and (a.col not in bottoms or a.row > bottoms[a.col].row):
                bottoms[a.col] = a
        if not bottoms:
            return
        a = random.choice(list(bottoms.values()))
        r = self.alien_rect(a)
        self.bombs.append([float(r.centerx), float(r.bottom)])

    def move_bombs(self):
        speed = 2.4 + 0.35 * self.level
        ship = pygame.Rect(int(self.player_x) - 13, SHIP_Y, 26, 16)
        keep = []
        for bomb in self.bombs:
            bomb[1] += speed
            rect = pygame.Rect(int(bomb[0]) - 1, int(bomb[1]), 3, 8)
            if rect.top > HEIGHT or self.hit_barrier(rect):
                continue
            if rect.colliderect(ship):
                self.die()
                return
            keep.append(bomb)
        self.bombs = keep

    def die(self, n=1):
        self.lives = max(0, self.lives - n)
        self.dying = 90
        self.spawn_boom((int(self.player_x), SHIP_Y + 8), RED, 30)
        self.sfx.play("hit")

    # -- input -------------------------------------------------------------------
    def on_key(self, key):
        if self.state in ("title", "over"):
            if key in (pygame.K_RETURN, pygame.K_SPACE):
                self.new_game()
                self.state = "play"
                self.sfx.play("beep")
            return
        if key == pygame.K_p:
            self.paused = not self.paused
            return
        if self.paused:
            return
        if (key == pygame.K_SPACE and self.shot is None and not self.dying
                and not self.clear_timer):
            self.shot = pygame.Rect(int(self.player_x) - 1, SHIP_Y - 8, 2, 8)
            self.sfx.play("shoot")

    # -- drawing -----------------------------------------------------------------
    def text(self, msg, font, y, colour=WHITE):
        surf = font.render(msg, True, colour)
        self.screen.blit(surf, (WIDTH // 2 - surf.get_width() // 2, y))

    def draw_hud(self):
        s = self.screen
        left = self.font.render(f"SCORE {self.score:05d}", True, WHITE)
        mid = self.font.render(f"HI {max(self.high, self.score):05d}", True, WHITE)
        right = self.font.render(f"LIVES {self.lives}   WAVE {self.level}",
                                 True, WHITE)
        s.blit(left, (10, 8))
        s.blit(mid, (WIDTH // 2 - mid.get_width() // 2, 8))
        s.blit(right, (WIDTH - right.get_width() - 10, 8))

    def draw_title(self):
        self.text(TITLE, self.big, 70, GREEN)
        self.text("ENTER or SPACE to start", self.font, 160)
        self.text("A / D or ARROWS move    SPACE fire", self.small, 200, GREY)
        self.text("P pause    ESC quit", self.small, 220, GREY)
        self.text("squid 30    crab 20    octopus 10", self.small, 250, YELLOW)
        for i, (frames, _, _) in enumerate(self.kinds):
            self.screen.blit(frames[0], (WIDTH // 2 - 120 + i * 100, 285))

    def draw(self):
        s = self.screen
        s.fill(BLACK)
        if self.state == "title":
            self.draw_title()
            return

        self.draw_hud()
        pygame.draw.line(s, GREEN, (0, GROUND_Y), (WIDTH, GROUND_Y))
        for b in self.barriers:
            s.fill(GREEN, b)

        frame = self.step_count % 2
        for a in self.aliens:
            if a.alive:
                s.blit(self.kinds[a.kind][0][frame], self.alien_rect(a))

        if self.state == "play" and (not self.dying or (self.dying // 6) % 2 == 0):
            s.blit(self.ship, (int(self.player_x) - 13, SHIP_Y))
        if self.shot is not None:
            s.fill(WHITE, self.shot)
        for bx, by in self.bombs:
            x, y = int(bx), int(by)
            pts = [(x + (2 if i % 2 else -2), y + i * 2) for i in range(4)]
            pygame.draw.lines(s, WHITE, False, pts, 1)
        for p in self.particles:
            s.fill(p[5], (int(p[0]), int(p[1]), 2, 2))

        if self.clear_timer:
            self.text("WAVE CLEARED", self.big, 170, GREEN)
        if self.paused:
            self.text("PAUSED", self.big, 170, YELLOW)
        if self.state == "over":
            self.text("GAME OVER", self.big, 140, RED)
            self.text(f"score {self.score}", self.font, 215)
            self.text("ENTER to play again", self.font, 245)


def main():
    pygame.mixer.pre_init(22050, -16, 1, 512)
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption(TITLE)
    clock = pygame.time.Clock()
    game = Game(screen, Sfx())

    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                else:
                    game.on_key(event.key)
        game.update()
        game.draw()
        pygame.display.flip()
        clock.tick(FPS)
    pygame.quit()


if __name__ == "__main__":
    main()
