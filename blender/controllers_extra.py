"""Controllers that SteamVR has no model of on a PC without their own driver, so measure_controllers.py cannot measure them.
Their positions come from elsewhere and are less exact. Same form as controllers.json: SteamVR's device space, in mm.

How they move is not known either: the mod moves their parts by what is pressed on the virtual gamepad ('input').

psvr2   Sony's press photos for the face, on the tracking lights' positions (the ring and the plate's front edge), which
        Monado's pssense driver has, with where SteamVR's origin is. The ring is right; a button may be a few mm off.
cosmos  The WebXR input profile's model (htc-vive-cosmos), measured. Its origin is the grip's; that it lies 88 mm from
        SteamVR's, as with HTC's Focus 3, is an assumption.
"""


def _plate(n, height):
    """A point on a plate that faces straight ahead: r right, d towards the player, up from the surface."""
    y, z = n[1], n[2]
    return lambda r, d, up=1.0: [r, round(d * -z + (height + up) * y, 2), round(d * y + (height + up) * z, 2)]


def _pair(right, left_names, left_inputs, **rest):
    """Both hands: the left one is the mirror image."""
    both = dict(right=right, left={})
    for name, p in right.items():
        other = left_names.get(name, name)
        both['left'][other] = dict(p, at=[-p['at'][0], *p['at'][1:]], input=left_inputs.get(p['input'], p['input']))
    for side in both.values():
        for name, p in side.items():
            q = p['at']
            p['motion'] = dict(type='translate')
            if 'stick' in name:
                p['motion'] = dict(type='joystick', center=[q[0] / 1000, q[1] / 1000 - 0.008, q[2] / 1000 + 0.004], rotate_xyz=[0, 0, 0],
                                   joystick_rotation_x=[15, -15], joystick_rotation_y=[15, -15], press_translate=[0, -0.001, 0])
            elif name == 'trigger':
                p['motion'] = dict(type='rotate', pivot=[q[0] / 1000, q[1] / 1000 + 0.0076, q[2] / 1000 - 0.0142], axis=[1, 0, 0], value_mapping=[0, -14])
    return dict(both, estimated=True, **rest)


_N = (0, 0.777, -0.629)
_on = _plate(_N, -37.4)
# What the mod reads, right hand -> left hand.
LEFT = dict(stick_right='stick_left', trigger_right='trigger_left', bumper_right='bumper_left', south='west', east='north', start='select')

EXTRA = dict(
    psvr2=_pair(dict(
        stick=dict(at=_on(-3.8, 36), size=[19, 18, 19], input='stick_right'),
        cross=dict(at=_on(-20.3, 52), size=[10, 8, 10], input='south'),
        circle=dict(at=_on(-25.8, 38), size=[10, 8, 10], input='east'),
        options=dict(at=_on(16.2, 31.5), size=[7, 5, 7], input='start'),
        ps_system=dict(at=_on(-1.2, 58.5), size=[9, 5, 9], input=''),
        trigger=dict(at=[-4, -33.5, 68], size=[24, 24, 28], input='trigger_right'),
        grip=dict(at=[-19, -6, 100], size=[10, 24, 20], input='bumper_right')),
        dict(cross='square', circle='triangle', options='create'), LEFT, plate=dict(normal=_N, height=-37.4),
        model_left='playstation_vr2_sense_left', model_right='playstation_vr2_sense_right'),
    # The right one has the VIVE button (SteamVR's own) where the left one has the menu button.
    cosmos=_pair(dict(
        stick=dict(at=[5.9, -7, 42.6], size=[20.6, 22.9, 23.1], input='stick_right'),
        a=dict(at=[-11.8, 1.6, 58.3], size=[10.2, 8.1, 9.7], input='south'),
        b=dict(at=[-13.6, -8.7, 45.3], size=[10.1, 8.7, 9.3], input='east'),
        system=dict(at=[7.8, 3, 58], size=[8, 5, 8], input=''),
        bumper=dict(at=[1.8, -34.5, 43.2], size=[24.5, 13.4, 18.6], input='bumper_right'),
        trigger=dict(at=[2, -41.5, 55.5], size=[24.2, 21.3, 16], input='trigger_right'),
        grip=dict(at=[-8, -13.4, 87.4], size=[21.9, 22.7, 21.9], input='bumper_right')),
        dict(a='x', b='y', system='menu'), dict(LEFT, **{'': 'start'}), plate=dict(normal=(-0.06, 0.78, -0.62), height=-34),
        model_left='vive_cosmos_controller_left', model_right='vive_cosmos_controller_right'))
