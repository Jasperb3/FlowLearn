from pedalboard import load_plugin
from pathlib import Path

PLUGIN_DIR = Path("C:\\Program Files\\Common Files\\VST3")

delay_path = str(PLUGIN_DIR / "Deelay.vst3\\Contents\\x86_64-win\\Deelay.vst3")
pitchshifter_path = str(PLUGIN_DIR / "Auburn Sounds Inner Pitch 2.vst3\\Contents\\x86_64-win\\Auburn Sounds Inner Pitch 2.vst3")


delay = load_plugin(delay_path)
# Set parameters using attribute assignment
delay.tape = 0.2
delay.diffusion_amount = 0.4
delay.diffusion_size = 0.9
delay.duck = 0.2
delay.duck_attack = 0.5
delay.duck_release = 0.5
delay.feedback = 0.5
delay.modulation_amount = 0.5
delay.modulation_rate = 0.75
delay.time_ms = 0.5
delay.dry = 0.25
delay.wet = 0.75
delay.distortion = 0.2
delay.low_cut = 100.0
delay.high_cut = 18000.0
delay.spread = 0.75
delay.echo_offset = 0.0
delay.time_sync_normal = 0.0
delay.time_sync_triplet = 0.0
delay.time_sync_dotted = 0.0
delay.mode = 1.0
delay.distortion_function = 4.0
delay.diffusion_quality = 8.0
delay.feedback_filter = False
delay.post_distortion = False
delay.ms = True
delay.nrm = False
delay.trip = False
delay.dot = False
delay.pipo = False
delay.mono = False
delay.a = True
delay.b = False
delay.bypass_all = False
delay.bypass = False


pitchshifter_up = load_plugin(pitchshifter_path)
# Set parameters for pitchshifter_up (up 12 semitones)
pitchshifter_up.bypass = False
pitchshifter_up.preset = "Default"
pitchshifter_up.enabled = True
pitchshifter_up.pitch_st = 7.0         # Up 7 semitones
pitchshifter_up.formant_st = 0.0
pitchshifter_up.l_r_shift_cents = 0.0
pitchshifter_up.quality = "MAX"
pitchshifter_up.time_div = 3.0
pitchshifter_up.stereo_link = 100.0
pitchshifter_up.tonal_boost = 2.5
pitchshifter_up.out_gain_db = 1.0
pitchshifter_up.wet = 100.0
pitchshifter_up.rate = False
pitchshifter_up.game = False
pitchshifter_up.tube = True
pitchshifter_up.eq_low_db = 0.0
pitchshifter_up.eq_mid_db = 3.0
pitchshifter_up.eq_high_db = 6.0
pitchshifter_up.eq_cross1_hz = 200.0
pitchshifter_up.eq_cross2_hz = 2000.0
pitchshifter_up.delay = False
pitchshifter_up.time = 200.0
pitchshifter_up.fdbk = -9.9
pitchshifter_up.ping_pong = False
pitchshifter_up.delay_pan_deg = 0.0
pitchshifter_up.diffusion = 0.0
pitchshifter_up.spectrum = True
pitchshifter_up.robot = False
pitchshifter_up.engine = "I2"

pitchshifter_down = load_plugin(pitchshifter_path)
# Set parameters for pitchshifter_down (down 12 semitones)
pitchshifter_down.bypass = False
pitchshifter_down.preset = "Default"
pitchshifter_down.enabled = True
pitchshifter_down.pitch_st = -12.0      # Down 12 semitones
pitchshifter_down.formant_st = 0.0
pitchshifter_down.l_r_shift_cents = 0.0
pitchshifter_down.quality = "MAX"
pitchshifter_down.time_div = 3.0
pitchshifter_down.stereo_link = 100.0
pitchshifter_down.tonal_boost = 3.0
pitchshifter_down.out_gain_db = 0.0
pitchshifter_down.wet = 100.0
pitchshifter_down.rate = False
pitchshifter_down.game = False
pitchshifter_down.tube = True
pitchshifter_down.eq_low_db = 3.0
pitchshifter_down.eq_mid_db = 0.0
pitchshifter_down.eq_high_db = -3.0
pitchshifter_down.eq_cross1_hz = 200.0
pitchshifter_down.eq_cross2_hz = 2000.0
pitchshifter_down.delay = False
pitchshifter_down.time = 200.0
pitchshifter_down.fdbk = -9.9
pitchshifter_down.ping_pong = False
pitchshifter_down.delay_pan_deg = 0.0
pitchshifter_down.diffusion = 0.0
pitchshifter_down.spectrum = True
pitchshifter_down.robot = False
pitchshifter_down.engine = "I2"



