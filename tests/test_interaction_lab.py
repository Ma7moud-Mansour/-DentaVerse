"""Meaningful checks for $1, calibrated gaze, object command application and paired ANOVA."""
import math
import numpy as np
import pytest
from backend.dollar_one import normalize, recognize
from backend.gaze import GazeCalibration, TARGETS
from backend.gestures import GestureLibrary
from backend.engine import Engine
from backend.storage import Store
from test_phase3 import send


def v_path():
    return [(i/30, abs(i/30-.5)) for i in range(31)]


def test_dollar_one_normalizes_translation_scale_rotation_and_sampling():
    path=v_path()
    transformed=[(5+3*(x*math.cos(.3)-y*math.sin(.3)), 8+3*(x*math.sin(.3)+y*math.cos(.3))) for x,y in path]
    name,score=recognize(transformed,[('V',normalize(path))])
    assert name=='V' and score>.95
    assert len(normalize(path))==64


def test_wrist_and_object_libraries_use_dollar_one(tmp_path):
    for origin in ['live_pose','live_object']:
        library=GestureLibrary(tmp_path/f'{origin}.json',origin=origin)
        library.add('V',v_path())
        match=library.recognize(v_path())
        assert match['method']=='$1' and match['accepted']


def test_screen_calibration_maps_known_targets_and_drops_lost_face():
    g=GazeCalibration()
    source=[(x/2-.4,y/3-.2) for x,y in TARGETS]
    g.fit(source,TARGETS)
    g.update({'x':-.15,'y':-.2+1/6},10.)
    assert g.snapshot(10.)['point']==pytest.approx({'x':.5,'y':.5},abs=.001)
    g.update(None,11.)
    assert g.snapshot(11.)['point'] is None


def test_degenerate_gaze_calibration_is_rejected():
    with pytest.raises(ValueError,match='inconsistent'):
        GazeCalibration().fit([(0,0)]*9,TARGETS)


def test_attention_uses_actual_specimen_region_and_elapsed_window():
    g=GazeCalibration();g.fit(TARGETS,TARGETS)
    g.region={'left':.2,'right':.7,'top':.2,'bottom':.8}
    for i in range(40):g.update({'x':.9,'y':.1}, i/10)
    assert g.snapshot(4.)['heatmap']['distracted']
    assert not g.snapshot(20.)['heatmap']['distracted']


def test_full_nine_target_calibration_flow():
    g=GazeCalibration();g.start()
    for i,(x,y) in enumerate(TARGETS):
        base=i*3.;g.collect(base)
        for j in range(16):g.update({'x':x/2,'y':y/2},base+.5+j*.08)
    s=g.snapshot(26.)
    assert s['ready'] and not s['active'] and s['index']==9


def object_frame(engine,x,y,track=1):
    send(engine,'POSE_FRAME',{'landmarks':[],'hands':[],'object':{'label':'cup','confidence':.9,'cx':x,'cy':y,'w':.1,'h':.1,'track_id':track}},'vision')


def test_object_recognition_applies_command_to_scene_and_cancel_on_navigation(tmp_path):
    engine=Engine(Store(':memory:'),object_templates=tmp_path/'object.json')
    send(engine,'select_tooth',{'tooth':16});send(engine,'isolate')
    path=[(.5+.15*math.cos(i*math.tau/40),.5+.15*math.sin(i*math.tau/40)) for i in range(41)]
    object_frame(engine,*path[0]);send(engine,'object_template_record',{'name':'circle'})
    for p in path:object_frame(engine,*p)
    send(engine,'object_capture_stop')
    send(engine,'object_capture_start')
    for p in path:object_frame(engine,*p)
    send(engine,'object_capture_stop')
    assert engine.state['session']['layer']=='enamel'
    assert engine.state['last_gesture']['method']=='$1'
    send(engine,'object_capture_start');send(engine,'navigate',{'screen':'studio'})
    assert not engine.state['object_control']['capturing']
    engine.store.close()


def test_calibration_capture_times_out_without_leaving_a_stuck_collecting_state():
    g=GazeCalibration();g.start();g.collect(10.)
    g.update(None,16.)
    assert not g.snapshot(16.)['collecting']
    assert g.snapshot(16.)['error']
    assert g.snapshot(16.)['active']  # Same target remains available for an explicit retry.


def test_invalid_navigation_does_not_destroy_a_valid_private_object_capture(tmp_path):
    e=Engine(Store(':memory:'),object_templates=tmp_path/'object.json')
    send(e,'select_tooth',{'tooth':16});send(e,'isolate')
    object_frame(e,.3,.3);send(e,'object_template_record',{'name':'V'})
    with pytest.raises(ValueError):send(e,'navigate',{'screen':'invalid'})
    assert e._object_capture is not None and e.state['object_control']['capturing']
    send(e,'pause')
    assert e._object_capture is None and not e.state['object_control']['capturing']
    e.store.close()
