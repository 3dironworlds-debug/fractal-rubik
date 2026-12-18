"""P04.2 clickable, RTL in-canvas HUD, using PyGfx's screen-space pass.

All hit rectangles and visual objects use logical canvas pixels. No Qt, HTML,
web server or new dependency is required, so existing P03 .venv is reusable.
The screen-space camera has its origin at the TOP LEFT (invert_y=True).
"""
from __future__ import annotations
from dataclasses import dataclass
from .i18n import language, translate, toggle


@dataclass(frozen=True)
class ButtonRect:
    action: str
    label: str
    x: float
    y: float
    width: float
    height: float

    def contains(self, x: float, y: float) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height


def button_layout(width: float, height: float) -> list[ButtonRect]:
    """Stable mouse hit rectangles shared with the GPU display."""
    left, panel_width, gutter = 16.0, 230.0, 6.0
    full = panel_width - 24.0
    half = (full - gutter) / 2
    third = (full - 2 * gutter) / 3
    result = []

    def add(action, text, y, col=0, cols=2, h=34):
        w = full if cols == 1 else half if cols == 2 else third
        x = left + 12 + col * (w + gutter)
        result.append(ButtonRect(action, text, x, y, w, h))

    add('start_free', 'بازی آزاد', 67, 0)
    add('start_timed', 'بازی زمان‌دار', 67, 1)
    add('big', 'روبیک بزرگ', 122, 0)
    add('mini', 'روبیک کوچک', 122, 1)
    for col, axis in enumerate('xyz'):
        add('axis_' + axis, axis.upper(), 175, col, cols=3, h=30)
    for col, layer in enumerate((-1, 0, 1)):
        add('layer_' + str(layer), str(layer), 213, col, cols=3, h=30)
    add('turn_neg', 'چرخش -۹۰°', 252)
    add('turn_pos', 'چرخش +۹۰°', 252, 1)
    add('scramble_active', 'مخلوط انتخابی', 307, cols=1)
    add('scramble_all', 'مخلوط همه روبیک‌ها', 348, cols=1)
    add('undo', 'بازگشت', 398, 0)
    add('redo', 'انجام دوباره', 398, 1)
    add('pause', 'توقف / ادامه', 442)
    add('stop_queue', 'لغو صف', 442, 1)
    add('save', 'ذخیره', 488)
    add('load', 'بارگذاری', 488, 1)
    add('camera', 'دوربین اولیه', 533)
    add('help', 'راهنما', 533, 1)
    add('speed_faster', 'سریع‌تر', 578)
    add('speed_slower', 'آهسته‌تر', 578, 1)
    add('restart', 'بازی جدید', 624)
    add('status', 'گزارش پیشرفت', 624, 1)
    return [b for b in result if b.y + b.height + 12 <= height]


def hit_test(buttons: list[ButtonRect], x: float, y: float) -> str | None:
    for b in buttons:
        if b.contains(x, y):
            return b.action
    return None


class GameHud:
    """Renderer-facing overlay; can be replaced without changing game rules."""

    BG = '#0d1525'
    PANEL = '#1b2b45'
    BUTTON = '#29405e'
    ACTIVE = '#155e75'
    ACCENT = '#0f766e'
    MUTED = '#526477'
    TEXT = '#f1f5f9'
    SOFT = '#b9cddd'
    # All 2-D pieces use the SAME overlay render queue. In P04.1, differently
    # queued opaque panels could cover the text entirely, irrespective of z.
    # Higher render_order draws later; disable depth writes for this HUD.
    HUD_QUEUE = 4000


    def __init__(self, gfx, app):
        self.gfx = gfx
        self.lang = language()
        self.app = app
        self.scene = gfx.Scene()
        self.camera = gfx.ScreenCoordsCamera(invert_y=True)
        self.width, self.height = app.rig.width, app.rig.height
        self.buttons: list[ButtonRect] = []
        self.nodes = []
        self.stats = {}
        self.button_objects = {}
        self.help_open = False
        self.message = 'یک حالت بازی را انتخاب کنید.'
        self._last_stat = None
        self.win_nodes = []
        self.win_time = None
        self.rebuild()

    def _rect(self, x, y, w, h, color, z=0.01):
        gfx = self.gfx
        material = gfx.MeshBasicMaterial(
            color=color, side='both', alpha_mode='blend',
            depth_test=False, depth_write=False, render_queue=self.HUD_QUEUE,
        )
        mesh = gfx.Mesh(gfx.plane_geometry(1, 1), material)
        # The same Z for all HUD items; explicit ordering is deterministic on
        # both WGPU/Vulkan and WGPU/D3D12, regardless of depth-buffer state.
        mesh.local.position = (x + w / 2, y + h / 2, 0.0)
        mesh.local.scale = (w, h, 1)
        mesh.render_order = int(round(-z * 1000))
        self.scene.add(mesh)
        self.nodes.append(mesh)
        return mesh

    @staticmethod
    def _is_rtl(value):
        return any('\u0600' <= c <= '\u08ff' for c in str(value))

    def _set_text(self, node, value):
        # Dynamic status strings can switch from a Latin placeholder to
        # Persian text, so their direction must be updated on every change.
        value = translate(value, self.lang)
        node.direction = 'rtl' if self._is_rtl(value) else 'ltr'
        node.set_text(str(value))

    def _text(self, value, x, y, size=14, color=TEXT, anchor='middle-center', z=0.005):
        gfx = self.gfx
        # The font fallback in PyGfx includes Arabic glyphs and shaping.
        # Supply the direction explicitly to avoid ambiguities when a string
        # contains Persian words, punctuation and Western numerals.
        value = translate(value, self.lang)
        rtl = self._is_rtl(value)
        material = gfx.TextMaterial(
            color=color, aa=True, alpha_mode='blend',
            depth_test=False, depth_write=False, render_queue=self.HUD_QUEUE,
        )
        text = gfx.Text(
            text=str(value), screen_space=True, font_size=size,
            anchor=anchor, direction='rtl' if rtl else 'ltr',
            material=material,
        )
        text.local.position = (x, y, 0.0)
        # Always draw labels AFTER panel and button surfaces, never behind.
        text.render_order = int(round(-z * 1000))
        self.scene.add(text)
        self.nodes.append(text)
        return text

    def rebuild(self):
        for node in self.nodes:
            self.scene.remove(node)
        self.nodes.clear()
        self.button_objects.clear()
        self.stats.clear()
        self.win_nodes.clear()
        self.win_time = None
        self._last_stat = None
        w, h = self.width, self.height
        left_panel_height = min(h-24, 730)
        self._rect(12, 12, 238, left_panel_height, self.PANEL)
        self._rect(12, 12, 238, 42, '#122438')
        self._text('روبیک تو در تو', 130, 33, size=18, color='#67e8f9')
        self._text('انتخاب حالت بازی', 130, 59, size=11, color=self.SOFT)
        self._text('انتخاب اندازه', 130, 111, size=11, color=self.SOFT)
        self._text('محور چرخش', 130, 164, size=11, color=self.SOFT)
        self._text('لایه (بیرونی / وسط)', 130, 203, size=10, color=self.SOFT)
        self._text('چرخش دستی', 130, 243, size=11, color=self.SOFT)
        self._text('پازل و ابزارها', 130, 295, size=11, color=self.SOFT)
        self.buttons = button_layout(w, h)
        self.buttons.append(ButtonRect("language", "EN / FA", 28, 665, 206, 24)) if h >= 700 else None
        for btn in self.buttons:
            mesh = self._rect(btn.x, btn.y, btn.width, btn.height, self.BUTTON, z=0.01)
            self._text(btn.label, btn.x + btn.width/2, btn.y + btn.height/2,
                       size=13 if len(btn.label) < 17 else 12, z=0.005)
            self.button_objects[btn.action] = mesh
        if h >= 750:
            self._text('روی خانهٔ رنگی بکشید تا بچرخد', 130, 700, size=11, color=self.SOFT)
            self._text('درگ راست: دوربین | چرخ ماوس: زوم', 130, 720, size=10, color=self.SOFT)
        sx, sw = w - 258, 244
        self._rect(sx, 12, sw, 302, self.PANEL)
        self._rect(sx, 12, sw, 40, '#12334b')
        self._text('وضعیت بازی', sx + sw / 2, 32, size=17, color='#67e8f9')
        labels = ['حالت', 'زمان', 'کوچک‌های حل‌شده', 'روبیک بزرگ',
                  'حرکت‌ها', 'رکورد زمان‌دار', 'وضعیت فعلی']
        for i, label in enumerate(labels):
            y = 73 + i * 33
            self._text(label, (sx + sw - 11 if self.lang == "fa" else sx + 11), y, size=11, color=self.SOFT,
                       anchor='middle-right' if self.lang == 'fa' else 'middle-left')
            self.stats[i] = self._text('—', (sx + 12 if self.lang == "fa" else sx + sw - 12), y, size=12,
                                       anchor='middle-left' if self.lang == 'fa' else 'middle-right', color=self.TEXT)
        self.stats['message'] = self._text('', sx + sw/2, 329, size=11, color='#fcd34d')
        self.stats['banner'] = self._text('', w/2, h - 35, size=17, color='#fde68a')
        if w >= 970 and h >= 560:
            # A full victory dialog overlays the game; no keyboard required.
            self.win_nodes.append(self._rect(w/2-270, h/2-125, 540, 250, '#15364c', z=-0.05))
            self.win_nodes.append(self._rect(w/2-270, h/2-125, 540, 6, '#fbbf24', z=-0.07))
            self.win_nodes.append(self._text('پیروزی! روبیک تو در تو حل شد', w/2, h/2-58,
                                             size=25, color='#fef08a', z=-0.09))
            self.win_time = self._text('', w/2, h/2-4, size=20, color='#a7f3d0', z=-0.09)
            self.win_nodes.append(self.win_time)
            self.win_nodes.append(self._text('برای بازی دوباره یکی از گزینه‌های بالا را انتخاب کنید',
                                             w/2, h/2+58, size=15, color=self.TEXT,
                                             z=-0.09))
            for node in self.win_nodes:
                node.visible = False
        self.apply_state()

    def pick(self, x, y):
        return hit_test(self.buttons, x, y)

    def apply_state(self):
        app = self.app
        s = app.session
        values = (
            {'menu':'انتخاب', 'timed':'زمان‌دار', 'free':'آزاد'}.get(s.mode, s.mode),
            app.display_time(),
            f'{app.visual_solved_count()}/27',
            'حل شده' if app.is_big_visual_solved() else 'مخلوط',
            str(s.moves),
            app.display_record(),
            {'menu':'آماده', 'playing':'در حال بازی', 'paused':'مکث', 'won':'برنده!'}[s.phase],
        )
        current = (values, self.message, self.help_open, app.mode, app.axis, app.layer,
                   app.animation is not None, app._scramble_active, s.phase)
        if current == self._last_stat:
            return
        self._last_stat = current
        for index, value in enumerate(values):
            self._set_text(self.stats[index], value)
        self._set_text(self.stats['message'], self.message)
        if s.phase == 'won':
            txt = 'تبریک! همهٔ روبیک‌ها حل شدند.'
        elif self.help_open:
            txt = 'ماوس چپ: چرخش | ماوس راست: دوربین'
        elif s.phase == 'menu':
            txt = 'برای شروع، یک حالت بازی انتخاب کنید.'
        elif s.phase == 'paused':
            txt = 'بازی متوقف است؛ دکمهٔ ادامه را بزنید.'
        else:
            txt = 'هدف: یک‌دست‌کردن رنگ همهٔ روبیک‌ها'
        self._set_text(self.stats['banner'], txt)
        for node in self.win_nodes:
            node.visible = s.phase == 'won'
        if self.win_time is not None:
            self._set_text(
                self.win_time,
                f'زمان {app.display_time()} | حرکت‌ها {s.moves}' if s.mode == 'timed'
                else f'حل کامل با {s.moves} حرکت')
        active_actions = {'big' if app.mode == 'BIG' else 'mini',
                          'axis_' + app.axis, 'layer_' + str(app.layer)}
        for act, mesh in self.button_objects.items():
            if act in active_actions:
                color = self.ACTIVE
            elif act in ('start_free', 'start_timed'):
                color = self.ACCENT
            elif act in ('undo', 'redo') and s.mode == 'timed':
                color = self.MUTED
            else:
                color = self.BUTTON
            mesh.material.color = color
        app.canvas.request_draw()

    def announce(self, message):
        self.message = message
        self.apply_state()

    def switch_language(self):
        self.lang = toggle(self.lang)
        self.rebuild()
