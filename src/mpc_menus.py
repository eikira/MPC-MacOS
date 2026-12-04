# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 MPC-macOS contributors
"""MPC-HC style menu bar and the two right-click player menus (short / long)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QCursor
from PySide6.QtWidgets import QMenu

import mpc_platform as P
from mpc_commands import AFTER_LABELS, RATES

AFTER_ORDER = ["nothing", "next_in_folder", "monitor_off", "close", "exit", "standby", "hibernate",
               "shutdown", "logoff", "lock"]
ASPECTS = [("Default", "-1"), ("4:3", "4:3"), ("5:4", "5:4"), ("16:9", "16:9"), ("16:10", "16:10"),
           ("21:9", "21:9"), ("2.35:1", "2.35:1")]


class Menus:
    # ---------------------------------------------------------------- actions
    def mk(self, key, text, slot=None, sc=None, checkable=False, checked=False, label=None):
        """Create one action (once) and remember it under `key` so every menu can reuse it."""
        if P.IS_MAC:
            sc = P.MAC_SHORTCUTS.get(key, sc)      # keep clear of Cmd+Q and friends
        a = self.act(text, slot, sc, checkable, checked)
        if label:
            a.setText(label)
        self.A[key] = a
        return a

    def _make_actions(self):
        s = self.settings
        mk = self.mk
        # --- file
        mk("quick_open", "Quick Open File…", self.open_dialog, "Ctrl+Q")
        mk("open_file", "Open File/URL…", self.open_file_url, "Ctrl+O", label="Open File/URL…")
        mk("open_dvd", "Open DVD/BD…", self.open_disc, "Ctrl+D")
        mk("open_url", "Open URL/Stream…", self.open_url, "Ctrl+U")
        mk("open_device", "Open Device…", self.open_device)
        mk("open_dir", "Open Directory…", self.open_directory)
        mk("save_as", "Save As…", self.save_copy)
        mk("save_image", "Save Image…", lambda: self.save_image(ask=True), "Alt+I")
        mk("save_image_auto", "Save Image (auto)", lambda: self.save_image(ask=False), "F5")
        mk("save_thumbs", "Save Thumbnails…", self.save_thumbnails, "Ctrl+Shift+I")
        mk("load_sub", "Load Subtitle…", self.load_subtitle, "Ctrl+L")
        mk("save_sub", "Save Subtitle…", self.save_subtitle)
        mk("reopen", "Reopen File", self.reopen, "Ctrl+E")
        mk("close", "Close", self.close_file, "Ctrl+C")
        mk("properties", "Properties", self.show_properties, "Shift+F10")
        mk("open_loc", "Open File Location", self.open_location)
        mk("trash", "Move to Trash", self.move_to_trash, "Shift+Del")
        mk("exit", "Exit", self.close, "Alt+X")
        self.act_disc = self.A["open_dvd"]
        # --- view
        mk("hide_menu", "Hide Menu (cycle)", self.toggle_caption_menu, "Ctrl+0")
        self.act_seekbar = mk("seekbar", "Seek Bar", lambda c: self._toggle_part("seek", c), "Ctrl+1", True, True)
        self.act_controls = mk("controls", "Controls", lambda c: self._toggle_part("toolbar", c), "Ctrl+2", True, True)
        self.act_status = mk("status", "Status", lambda c: self.statusBar().setVisible(c), "Ctrl+5", True, True)
        for key, dock, text, sc in (("info", self.dock_info, "Information", "Ctrl+3"),
                                    ("stats", self.dock_stats, "Statistics", "Ctrl+4"),
                                    ("playlist", self.dock_pl, "Playlist", "Ctrl+7")):
            a = dock.toggleViewAction()
            a.setText(text)
            a.setShortcut(sc)
            a.setShortcutContext(Qt.WindowShortcut)
            self.addAction(a)
            self.registry[text] = (a, sc)
            self.A[key] = a
        self.act_menubar = mk("menubar", "Show Menu", lambda c: self.menuBar().setVisible(c), None, True, True)
        g = QActionGroup(self)
        self.act_minimal = mk("v_min", "View: Minimal", lambda c: c and self.set_view_mode("minimal"), None, True, label="Minimal")
        self.act_compact = mk("v_cmp", "View: Compact", lambda c: c and self.set_view_mode("compact"), None, True, label="Compact")
        self.act_normal = mk("v_nrm", "View: Normal", lambda c: c and self.set_view_mode("normal"), None, True, True, label="Normal")
        for a in (self.act_minimal, self.act_compact, self.act_normal):
            g.addAction(a)
        mk("v_cycle", "Next View Preset", self.cycle_view, "V")
        mk("dark", "Dark Theme", self.set_dark_theme, None, True, s["theme"] != "light")
        self.act_fs = mk("fullscreen", "Fullscreen", self.toggle_fullscreen, "Alt+Return")
        mk("fullscreen_f", "Fullscreen (key)", self.toggle_fullscreen, "F")
        mk("fullscreen2", "Fullscreen (secondary monitor)", self.toggle_fullscreen_secondary, "Ctrl+Return")
        # zoom
        for key, text, sc, z in (("z25", "Zoom 25%", None, 0.25), ("z50", "Zoom 50%", "Alt+1", 0.5),
                                 ("z100", "Zoom 100%", "Alt+2", 1.0), ("z200", "Zoom 200%", "Alt+3", 2.0)):
            mk(key, text, lambda z=z: self.zoom_window(z), sc, label=text.replace("Zoom ", ""))
        mk("zfit", "Zoom: Auto Fit", lambda: self.zoom_autofit(False), "Alt+4", label="Auto Fit")
        mk("zfit2", "Zoom: Auto Fit (Larger Only)", lambda: self.zoom_autofit(True), "Alt+5", label="Auto Fit (Larger Only)")
        # video frame
        g = QActionGroup(self)
        for key, text, mode in (("vf_stretch", "Stretch To Window", "stretch"),
                                ("vf_inside", "Touch Window From Inside", "inside"),
                                ("vf_zoom1", "Zoom 1", "zoom1"), ("vf_zoom2", "Zoom 2", "zoom2"),
                                ("vf_outside", "Touch Window From Outside", "outside")):
            g.addAction(mk(key, "Video Frame: " + text, lambda c, mode=mode: c and self.vf_mode(mode),
                           None, True, mode == "inside", label=text))
        # aspect ratio
        g = QActionGroup(self)
        self.ar_actions = []
        for text, val in ASPECTS:
            a = mk("ar_" + val, "Aspect Ratio: " + text, lambda c, val=val: c and self.set_aspect(val),
                   None, True, val == "-1", label=text)
            g.addAction(a)
            self.ar_actions.append(a)
        mk("ar_next", "Next Aspect Ratio", self.ar_next)
        # pan & scan
        for key, text, op, sc in (
                ("p_inc", "Increase Size", "inc_size", "Ctrl+="), ("p_dec", "Decrease Size", "dec_size", "Ctrl+-"),
                ("p_incw", "Increase Width", "inc_width", None), ("p_decw", "Decrease Width", "dec_width", None),
                ("p_inch", "Increase Height", "inc_height", None), ("p_dech", "Decrease Height", "dec_height", None),
                ("p_left", "Move Left", "left", None), ("p_right", "Move Right", "right", None),
                ("p_up", "Move Up", "up", None), ("p_down", "Move Down", "down", None),
                ("p_center", "Center Image", "center", None),
                ("p_rcw", "Rotate Z +90°", "rot_cw", None), ("p_rccw", "Rotate Z −90°", "rot_ccw", None),
                ("p_flip", "Flip Vertically", "flip", None), ("p_mirror", "Mirror Horizontally", "mirror", None),
                ("p_tv", "Scale To 16:9 TV", "scale_tv", None), ("p_wide", "Scale To Widescreen 2.35:1", "scale_wide", None),
                ("p_ultra", "Scale To Ultra-Widescreen 2.39:1", "scale_ultra", None),
                ("p_reset", "Reset Pan && Scan", "reset", "Alt+0")):
            mk(key, "Pan&Scan: " + text, lambda op=op: self.pns(op), sc, label=text)
        # on top
        g = QActionGroup(self)
        self.top_actions = {}
        for mode, text in (("never", "Default"), ("always", "Always"), ("playing", "While Playing"),
                           ("video", "While Playing Video")):
            a = mk("top_" + mode, "On Top: " + text, lambda c, mode=mode: c and self._set_ontop(mode),
                   None, True, s["ontop_mode"] == mode, label=text)
            g.addAction(a)
            self.top_actions[mode] = a
        self.act_ontop = mk("ontop_toggle", "Always On Top", lambda: self._set_ontop(
            "never" if self.settings["ontop_mode"] == "always" else "always"), "Ctrl+T")
        mk("osd_name", "Show Filename in OSD", self.osd_show_filename, "Ctrl+Shift+F")
        mk("osd_time", "Show Time in OSD", self.toggle_osd_time, "Ctrl+Shift+T", True, False)
        mk("options", "Options…", self.show_options, "O")
        # --- play
        self.act_playpause = mk("playpause", "Play/Pause", self.toggle_pause, "Space")
        mk("stop", "Stop", self.stop, ".")
        mk("step_f", "Step Forward", self.frame_step, "Ctrl+Right")
        mk("step_b", "Step Backward", self.frame_back_step, "Ctrl+Left")
        mk("rate_up", "Increase Rate", lambda: self.change_speed(+1), "Ctrl+Up")
        mk("rate_down", "Decrease Rate", lambda: self.change_speed(-1), "Ctrl+Down")
        mk("rate_reset", "Reset Rate", lambda: self.set_speed(1.0), "Ctrl+R")
        self.rate_actions = []
        for r in RATES:
            a = mk(f"rate_{r}", f"Playback Rate {r}x", lambda c, r=r: c and self.set_speed(r), None, True,
                   r == 1.0, label=f"{r:g}x")
            self.rate_actions.append((r, a))
        g = QActionGroup(self)
        for mode, text in (("off", "Off"), ("file", "Repeat File"), ("playlist", "Repeat Playlist")):
            g.addAction(mk("rep_" + mode, "Repeat: " + text, lambda c, mode=mode: c and self.set_repeat(mode),
                           None, True, s["repeat"] == mode, label=text))
        mk("shuffle", "Shuffle", self.set_shuffle, None, True, False)
        mk("ab_a", "Set A Point", lambda: self._ab("a"), "[")
        mk("ab_b", "Set B Point", lambda: self._ab("b"), "]")
        mk("ab_cycle", "A-B Loop (cycle)", self.ab_loop, "Ctrl+B")
        mk("ab_clear", "Clear A-B Loop", lambda: self._ab("clear"))
        mk("filters_copy", "Copy Filter List to Clipboard", self.copy_filters)
        mk("shader_add", "Add Shader…", self.shader_add)
        mk("shader_clear", "Remove All Shaders", self.shader_clear)
        mk("a_next", "Next Audio Track", self.next_audio, "A")
        mk("a_prev", "Previous Audio Track", self.prev_audio, "Shift+A")
        mk("a_load", "Load Audio File…", self.audio_dub)
        mk("s_next", "Next Subtitle", self.next_sub, "S")
        mk("s_prev", "Previous Subtitle", self.prev_sub, "Shift+S")
        mk("s_toggle", "Subtitles On/Off", self.toggle_subs, "W")
        mk("s_reload", "Reload Subtitles", self.sub_reload)
        mk("s_override", "Override Placement/Style", self.toggle_override_style, None, True, bool(s["sub_override_ass"]))
        mk("a_delay_m", "Audio Delay −", lambda: self.delay("audio-delay", -s["audio_delay_step"] / 1000), "-")
        mk("a_delay_p", "Audio Delay +", lambda: self.delay("audio-delay", s["audio_delay_step"] / 1000), "+")
        mk("s_delay_m", "Subtitle Delay −", lambda: self.delay("sub-delay", -s["sub_delay_step"] / 1000), "F1")
        mk("s_delay_p", "Subtitle Delay +", lambda: self.delay("sub-delay", s["sub_delay_step"] / 1000), "F2")
        mk("s_pos_up", "Subtitle Position Up", lambda: self.sub_pos_step(-1))
        mk("s_pos_down", "Subtitle Position Down", lambda: self.sub_pos_step(1))
        mk("s_size_up", "Subtitle Size Up", lambda: self.sub_size_step(0.1))
        mk("s_size_down", "Subtitle Size Down", lambda: self.sub_size_step(-0.1))
        mk("vol_up", "Volume Up", lambda: self.change_volume(s["volume_step"]), "Up")
        mk("vol_down", "Volume Down", lambda: self.change_volume(-s["volume_step"]), "Down")
        self.act_mute = mk("mute", "Mute", self.toggle_mute, "M", True, False)
        mk("normalize", "Normalize", self.toggle_normalize, None, True, bool(s["audio_normalize"]))
        g = QActionGroup(self)
        self.after_actions = {}
        for k in AFTER_ORDER:
            a = mk("after_" + k, "After Playback: " + AFTER_LABELS[k], lambda c, k=k: c and self.set_after(k),
                   None, True, False, label=AFTER_LABELS[k])
            g.addAction(a)
            self.after_actions[k] = a
        for prop, text in (("brightness", "Brightness"), ("contrast", "Contrast"),
                           ("saturation", "Saturation"), ("hue", "Hue")):
            mk(prop + "_up", f"{text} Increase", lambda p=prop: self.color_step(p, 2))
            mk(prop + "_down", f"{text} Decrease", lambda p=prop: self.color_step(p, -2))
        mk("color_reset", "Reset Colour Settings", self.color_reset)
        # --- navigate
        mk("nav_prev", "Previous", lambda: self.navigate_step(-1), "PgUp")
        mk("nav_next", "Next", lambda: self.navigate_step(1), "PgDown")
        mk("file_prev", "Previous File", self.prev_item, "Ctrl+PgUp")
        mk("file_next", "Next File", self.next_item, "Ctrl+PgDown")
        mk("j_sb", "Jump Backward (small)", lambda: self.jump(-s["jump_small"]), "Left")
        mk("j_sf", "Jump Forward (small)", lambda: self.jump(s["jump_small"]), "Right")
        mk("j_mb", "Jump Backward (medium)", lambda: self.jump(-s["jump_medium"]), "Alt+Left")
        mk("j_mf", "Jump Forward (medium)", lambda: self.jump(s["jump_medium"]), "Alt+Right")
        mk("j_lb", "Jump Backward (large)", lambda: self.jump(-s["jump_large"]), "Shift+Left")
        mk("j_lf", "Jump Forward (large)", lambda: self.jump(s["jump_large"]), "Shift+Right")
        mk("j_kb", "Jump Backward (keyframe)", lambda: self.jump_keyframe(-1), "Ctrl+Alt+Left")
        mk("j_kf", "Jump Forward (keyframe)", lambda: self.jump_keyframe(1), "Ctrl+Alt+Right")
        mk("goto", "Go To…", self.goto_dialog, "Ctrl+G")
        mk("sub_prev", "Previous Subtitle Line", lambda: self.goto_sub(-1), "Ctrl+Shift+Left")
        mk("sub_next", "Next Subtitle Line", lambda: self.goto_sub(1), "Ctrl+Shift+Right")
        # --- favorites / help
        mk("fav_add", "Add to Favorites…", self.add_favorite, "Ctrl+Shift+D")
        mk("fav_quick", "Quick Add Favorite", self.quick_add_favorite, "Ctrl+Shift+Q")
        mk("fav_organize", "Organize Favorites…", self.organize_favorites, "Ctrl+Shift+O")
        mk("cli_help", "Command Line Switches…", self.cli_help)
        mk("about", "About…", self.about)
        if P.IS_MAC:        # macOS moves these into the application menu ("MPC-macOS")
            self.A["about"].setMenuRole(QAction.AboutRole)
            self.A["options"].setMenuRole(QAction.PreferencesRole)
            self.A["exit"].setMenuRole(QAction.QuitRole)

    # ----------------------------------------------------------------- helpers
    def _set_ontop(self, mode):
        self.settings["ontop_mode"] = mode
        self.update_ontop()

    def _ab(self, which):
        if which == "a":
            self.mpv.command("set", "ab-loop-a", str(self.pos))
            self.osd("A-B loop: A set")
        elif which == "b":
            self.mpv.command("set", "ab-loop-b", str(self.pos))
            self.osd("A-B loop: B set")
        else:
            self.mpv.command("set", "ab-loop-a", "no")
            self.mpv.command("set", "ab-loop-b", "no")
            self.osd("A-B loop: off")

    def cycle_view(self):
        order = ["minimal", "compact", "normal"]
        nxt = order[(order.index(self.view_mode) + 1) % 3]
        {"minimal": self.act_minimal, "compact": self.act_compact, "normal": self.act_normal}[nxt].setChecked(True)

    def _dyn(self, parent, title, filler):
        """Submenu that is (re)filled each time it opens."""
        m = parent.addMenu(title)
        m.aboutToShow.connect(lambda m=m: filler(m))
        return m

    def _add(self, menu, *keys):
        for k in keys:
            if k is None:
                menu.addSeparator()
            else:
                menu.addAction(self.A[k])

    def _sync_dynamic_checks(self):
        mode = self.settings["ontop_mode"]
        for k, a in self.top_actions.items():
            a.blockSignals(True)
            a.setChecked(k == mode)
            a.blockSignals(False)
        eff = self.effective_after()
        for k, a in self.after_actions.items():
            a.blockSignals(True)
            a.setChecked(k == eff)
            a.blockSignals(False)
        self.A["dark"].blockSignals(True)
        self.A["dark"].setChecked(self.settings["theme"] != "light")
        self.A["dark"].blockSignals(False)
        self.A["shuffle"].blockSignals(True)
        self.A["shuffle"].setChecked(self.shuffle)
        self.A["shuffle"].blockSignals(False)

    # ------------------------------------------------------- submenu layouts
    def lay_file(self, m):
        self._add(m, "quick_open", "open_file", "open_dvd", "open_url", "open_device", "open_dir")
        self._dyn(m, "Open Disc", self.fill_disc_menu)
        self._dyn(m, "Recent Files", self.fill_recent)
        m.addSeparator()
        self._add(m, "save_as", "save_image", "save_image_auto", "save_thumbs", None,
                  "load_sub", "save_sub", None, "reopen", "close", None,
                  "properties", "open_loc", "trash", None, "exit")

    def lay_zoom(self, m):
        self._add(m, "z25", "z50", "z100", "z200", None, "zfit", "zfit2")

    def lay_frame(self, m):
        self._add(m, "vf_stretch", "vf_inside", "vf_zoom1", "vf_zoom2", "vf_outside")

    def lay_aspect(self, m):
        for a in self.ar_actions:
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.A["ar_next"])

    def lay_pan(self, m):
        self._add(m, "p_inc", "p_dec", None, "p_incw", "p_decw", "p_inch", "p_dech", None,
                  "p_left", "p_right", "p_up", "p_down", "p_center", None,
                  "p_rcw", "p_rccw", "p_flip", "p_mirror", None,
                  "p_tv", "p_wide", "p_ultra", None, "p_reset")

    def lay_ontop(self, m):
        self._add(m, "top_never", "top_always", "top_playing", "top_video")

    def lay_presets(self, m):
        self._add(m, "v_min", "v_cmp", "v_nrm", None, "v_cycle")

    def lay_rate(self, m):
        self._add(m, "rate_up", "rate_down", "rate_reset", None)
        for _r, a in self.rate_actions:
            m.addAction(a)

    def lay_repeat(self, m):
        self._add(m, "rep_off", "rep_file", "rep_playlist", None, "shuffle")

    def fill_audio_menu(self, m):
        self._fill_track_menu(m, "audio", "aid")
        m.addSeparator()
        self._add(m, "a_next", "a_prev", "a_load", None, "a_delay_m", "a_delay_p")

    def fill_sub_menu(self, m):
        self._fill_track_menu(m, "sub", "sid")
        subs = self._tracks("sub")
        if subs:
            sec = m.addMenu("Secondary Subtitle")
            g = QActionGroup(sec)
            cur = self.prop_get("secondary-sid", False)
            off = sec.addAction("None")
            off.setCheckable(True)
            off.setChecked(cur in (False, "no", None))
            off.triggered.connect(lambda: self.set_secondary_sub("no"))
            g.addAction(off)
            for t in subs:
                a = sec.addAction(self._track_label(t))
                a.setCheckable(True)
                a.setChecked(bool(t.get("secondary-selected")))
                a.triggered.connect(lambda _c, i=t["id"]: self.set_secondary_sub(i))
                g.addAction(a)
        m.addSeparator()
        self._add(m, "s_next", "s_prev", "s_toggle", None, "s_reload", "save_sub", "s_override", None,
                  "s_delay_m", "s_delay_p", "s_pos_up", "s_pos_down", "s_size_up", "s_size_down")

    def fill_video_menu(self, m):
        self._fill_track_menu(m, "video", "vid")

    def lay_volume(self, m):
        self._add(m, "vol_up", "vol_down", "mute", None, "normalize")

    def lay_after(self, m):
        self._sync_dynamic_checks()
        for k in AFTER_ORDER:
            m.addAction(self.after_actions[k])

    def lay_navigate(self, m):
        self._add(m, "nav_prev", "nav_next", "file_prev", "file_next", None,
                  "j_sb", "j_sf", "j_mb", "j_mf", "j_lb", "j_lf", "j_kb", "j_kf", None,
                  "sub_prev", "sub_next", None)
        self._dyn(m, "Chapters", self.fill_chapters)
        m.addSeparator()
        m.addAction(self.A["goto"])

    def lay_view(self, m):
        self._add(m, "hide_menu", None, "seekbar", "controls", "info", "stats", "status", "playlist", None)
        self.lay_presets(m.addMenu("Presets"))
        self._add(m, "dark", None, "fullscreen", "fullscreen2", None)
        self.lay_zoom(m.addMenu("Zoom"))
        self.lay_frame(m.addMenu("Video Frame"))
        self.lay_aspect(m.addMenu("Aspect Ratio"))
        self.lay_pan(m.addMenu("Pan && Scan"))
        sub = m.addMenu("On Top")
        sub.aboutToShow.connect(self._sync_dynamic_checks)
        self.lay_ontop(sub)
        m.addSeparator()
        self._add(m, "osd_name", "osd_time", None, "options")

    # ------------------------------------------------------------- menu bar
    def _build_menus(self):
        self.A = {}
        self.shuffle = False
        self._played = set()
        self.after_override = None
        self._caption_state = 0
        self._osd_time = False
        self._pending_dub = None
        self._fs_mon_ovr = None
        self._make_actions()
        mb = self.menuBar()

        self.menu_file = m = mb.addMenu("&File")
        self.lay_file(m)

        self.menu_view = m = mb.addMenu("&View")
        self.lay_view(m)

        self.menu_play = m = mb.addMenu("&Play")
        self._add(m, "playpause", "stop", None, "step_f", "step_b", None)
        self.lay_rate(m.addMenu("Playback Rate"))
        self.lay_repeat(m.addMenu("Repeat"))
        m.addMenu("A-B Loop").addActions([self.A["ab_a"], self.A["ab_b"], self.A["ab_cycle"], self.A["ab_clear"]])
        m.addSeparator()
        self.menu_filters = self._dyn(m, "Filters", self.fill_filters)
        self.menu_shaders = self._dyn(m, "Shaders", self.fill_shaders)
        self.menu_audio = self._dyn(m, "Audio", self.fill_audio_menu)
        self.menu_subs = self._dyn(m, "Subtitles", self.fill_sub_menu)
        self.menu_video = self._dyn(m, "Video Stream", self.fill_video_menu)
        sub = m.addMenu("Volume")
        self.lay_volume(sub)
        sub = m.addMenu("After Playback")
        sub.aboutToShow.connect(self._sync_dynamic_checks)
        self.lay_after(sub)
        m.addSeparator()
        sub = m.addMenu("Colour")
        for p in ("brightness", "contrast", "saturation", "hue"):
            sub.addAction(self.A[p + "_up"])
            sub.addAction(self.A[p + "_down"])
        sub.addSeparator()
        sub.addAction(self.A["color_reset"])

        self.menu_nav = m = mb.addMenu("&Navigate")
        self.lay_navigate(m)

        self.menu_fav = m = mb.addMenu("F&avorites")
        m.aboutToShow.connect(lambda m=m: self.fill_favorites(m))
        self.fill_favorites(m)

        m = mb.addMenu("&Help")
        self._add(m, "cli_help", None, "about")

    # --------------------------------------------------- right-click menus
    def player_menu(self, long, pos=None):
        """MPC-HC 'Player menu (short)' / '(long)' shown at the mouse position."""
        self._sync_dynamic_checks()
        if long:
            # the menu-bar menus are shared (and owned by) this popup, so it is built once and kept
            if getattr(self, "_long_menu", None) is None:
                self._long_menu = QMenu(self)
                for act in self.menuBar().actions():
                    self._long_menu.addMenu(act.menu())
            menu = self._long_menu
        else:
            # built once and kept: it shares actions (e.g. the dock toggles) that a deleted menu would take along
            if getattr(self, "_short_menu", None) is None:
                menu = self._short_menu = QMenu(self)
                self._add(menu, "open_file", "open_dvd")
                self._dyn(menu, "Recent Files", self.fill_recent)
                menu.addSeparator()
                self._add(menu, "playpause", "stop")
                self.lay_navigate(menu.addMenu("Navigate"))
                menu.addSeparator()
                self._add(menu, "fullscreen")
                self.lay_zoom(menu.addMenu("Zoom"))
                self.lay_aspect(menu.addMenu("Aspect Ratio"))
                self.lay_view(menu.addMenu("View"))
                menu.addSeparator()
                self._dyn(menu, "Audio", self.fill_audio_menu)
                self._dyn(menu, "Subtitles", self.fill_sub_menu)
                fav = menu.addMenu("Favorites")
                fav.aboutToShow.connect(lambda: self.fill_favorites(fav))
                self.fill_favorites(fav)
                sub = menu.addMenu("After Playback")
                sub.aboutToShow.connect(self._sync_dynamic_checks)
                self.lay_after(sub)
                menu.addSeparator()
                self._add(menu, "properties", "options", None, "exit")
            menu = self._short_menu
        self._ctx_open = True
        menu.exec(pos or QCursor.pos())
        self._ctx_open = False
