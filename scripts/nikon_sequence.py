"""Replay documented state changes with explicit, local scenario premises."""
from collections import defaultdict

import nikon_behavior as behavior
import research_graph as graph


# Only these results are writes. Other effects are evaluated anew, even when
# their names also occur on the input side of the rule catalog.
WRITES = {
    'flash_mode': 'flash_mode',
    'photo_auto_iso': 'photo_auto_iso',
    'photo_delete_prompt': 'photo_delete_prompt',
    'next_state': 'state',
    'next_hdmi': 'hdmi',
    'next_display': 'display_state',
    'mode_next': 'mode',
    'standby_next': 'standby',
    'remote_next': 'remote_state',
    'focus_lock_next': 'focus_lock',
    'exposure_lock_next': 'exposure_lock',
    **{f'{key}_next': key for key in (
        'display_state', 'file_number_sequence', 'i_menu_adjustment', 'live_view_info',
        'playback_state', 'radio_transmitter', 'remote_led',
        'subject_tracking', 'thumbnail_count', 'photo_multiple_exposure',
        'photo_interval_timer', 'photo_time_lapse', 'photo_focus_shift',
        'photo_retouch_changes', 'photo_released_button_dial_adjust',
        'wifi_pc_connection', 'photo_memo_record', 'photo_memo_play',
        'photo_focus_memory', 'photo_flexible_program', 'photo_long_exposure',
        'photo_hdr', 'photo_wb_direct_measurement', 'wifi_photo_upload',
        'remote_other_network_connections',
    )},
    'photo_memo_record_next': 'photo_memo_record_state',
    'photo_memo_play_next': 'photo_memo_play_state',
    'photo_focus_memory_next': 'photo_focus_memory_state',
}

# Model a subset of saveable menu settings, not the contents of the physical
# bank. In particular release mode, setup settings and runtime state are not
# copied. "mode" is the photo/movie selector, not the saved exposure mode.
BANK_FIELDS = frozenset({
    'photo_exposure_mode', 'exposure', 'photo_shutter_speed', 'photo_exposure_compensation',
    'frame_mode', 'size', 'fps', 'slow', 'quality', 'container', 'area',
    'pc_request', 'movie_focus_mode', 'photo_focus_mode', 'focus_mode',
    'focus', 'evr', 'white_balance', 'photo_active_d_lighting',
    'movie_wb_setting', 'movie_pc_setting', 'movie_adl_setting', 'movie_vr_setting',
})
BANK_ACTIONS = {
    'save_user_settings': 'save',
    'reset_user_settings': 'reset',
}
BANKS = ('u1', 'u2', 'u3')

# Opaque scenario values, never parsed as distances or derived from firmware.
LOCAL = {'focus_position', 'tracking_af_point', 'pre_tracking_point',
         'remote_state', 'exposure_lock', 'camera_focus_position_source', 'radio_transmitter',
         'remote_other_network_connections', 'photo_exposure_compensation'}
DOMAINS = {
    'mode': ('movie', 'photo', 'playback'),
    'state': ('ready', 'idle', 'recording', 'external_recording', 'raw_recording'),
    'hdmi': ('active', 'off', 'inactive', 'disconnected'),
    'depth': ('8', '10'),
    'tone': ('off', 'nlog', 'hlg'),
    'active_tone': ('off', 'nlog', 'hlg'),
    'evr': ('on', 'off'),
    'active_evr': ('yes', 'no'),
    'view_assist': ('on', 'off'),
    'user_mode': BANKS + ('p', 's', 'a', 'm', 'auto'),
    'camera_user_setup_target': BANKS,
    'power_switch': ('on', 'off'),
    'standby': ('active', 'expired'),
    'file_number_sequence': ('on', 'off', 'reset'),
    'photo_hdr': ('on', 'off'),
    'photo_hdr_mode': ('single', 'series', 'off'),
    'photo_wb_direct_measurement': ('active', 'ended'),
    'playback_zoom': ('active', 'inactive'),
    'remote_other_network_connections': ('connected', 'disconnected'),
    'radio_transmitter': ('on', 'off'),
    'remote_power': ('on', 'off'),
    'remote_led': ('off', 'green_1hz', 'green_2hz', 'green_every_3s',
                   'orange_once', 'orange_twice', 'red_once', 'red_twice'),
}
INVALIDATED_BY = {
    'flash_mode': {'photo_shoe_flash'},
    'photo_auto_iso': {'photo_exposure_mode'},
    'photo_delete_prompt': {'mode', 'power_switch', 'image_protection', 'photo_card_count_at_capture',
                            'photo_secondary_slot_function_at_capture', 'playback_state'},
    'photo_image_area_effect': {'photo_lens_format', 'lens_type', 'lens'},
    'active_tone': {'mode', 'hdmi', 'depth', 'tone', 'power_switch'},
    'active_evr': {'mode', 'hdmi', 'depth', 'evr', 'frame_mode', 'size', 'fps', 'slow',
                   'power_switch'},
    'focus_lock': {'mode', 'power_switch', 'photo_focus_mode', 'focus_mode', 'movie_focus_mode',
                   'focus', 'lens', 'lens_type'},
    'focus_lock_source': {'mode', 'power_switch', 'photo_focus_mode', 'focus_mode',
                          'movie_focus_mode', 'focus', 'lens', 'lens_type'},
    'exposure_lock': {'mode', 'power_switch'},
    'focus_position': {'lens', 'lens_type', 'power_switch'},
    'camera_focus_position_source': {'lens', 'lens_type', 'power_switch', 'focus_position'},
    'state': {'mode', 'power_switch'},
    'remote_link': {'remote_controller', 'remote_power', 'power_switch'},
    'remote_led': {'remote_controller', 'remote_power'},
    'remote_state': {'remote_controller', 'remote_power'},
    'remote_other_network_connections': {'remote_controller', 'power_switch'},
}
EDGES = {'memo_button', 'photo_focus_point_move', 'camera_user_setup_action',
         'camera_user_setup_target'}
HARD_INTERRUPTS = {'power_off', 'power_on', 'power_cycle', 'power_disconnected',
                   'battery_exhausted'}
LENS_INTERRUPTS = {'lens_removed', 'lens_detached'}
STANDBY_EXPIRY = {'standby_expired', 'standby_timer_expiry'}
MOVIE_RESET_FIELDS = {'frame_mode', 'size', 'fps', 'slow', 'quality', 'container', 'area',
                      'pc_request', 'movie_focus_mode', 'focus', 'evr', 'active_evr',
                      'movie_wb_setting', 'movie_pc_setting', 'movie_adl_setting', 'movie_vr_setting'}
CUSTOM_RESET_FIELDS = {'af_s_priority', 'photo_af_s_priority', 'photo_af_c_priority',
                       'photo_focus_point_wrap', 'photo_easy_exposure_compensation_setting',
                       'photo_af_activation', 'photo_out_of_focus_release', 'assigned_role',
                       'assigned_control', 'ok_role', 'file_number_sequence'}
RESET_EFFECTS = (
    ('movie_shooting_settings_next', MOVIE_RESET_FIELDS, {
        'frame_mode': 'movie_reset_frame_mode',
        'evr': 'movie_reset_evr',
    }),
    ('camera_custom_settings_next', CUSTOM_RESET_FIELDS, {
        'af_s_priority': 'custom_reset_af_s_priority',
        'photo_af_s_priority': 'custom_reset_af_s_priority',
        'photo_af_c_priority': 'custom_reset_af_c_priority',
        'photo_focus_point_wrap': 'custom_reset_focus_point_wrap',
        'photo_easy_exposure_compensation_setting': 'custom_reset_easy_exposure_compensation',
        'file_number_sequence': 'custom_reset_file_number_sequence',
    }),
)


def event_domains(rules):
    domains = defaultdict(set)
    for rule in rules.values():
        for key, value in rule['when'].items():
            if key == 'event' or key.endswith('_event') or key in EDGES:
                domains[key].update(behavior.choices(value))
    # Retain the former passage.125 spelling at the scenario boundary.
    if 'standby_expired' in domains['photo_event']:
        domains['photo_event'].update(STANDBY_EXPIRY)
        domains['event'].update(STANDBY_EXPIRY)
    return domains


def validate_values(values, events):
    graph.require(isinstance(values, dict), 'expected a JSON object of premises')
    for key, value in values.items():
        graph.string(key)
        graph.string(value)
        domain = DOMAINS.get(key) or events.get(key)
        graph.require(not domain or value in domain, f'unlisted token: {key}={value}')


def normalize_bank_aliases(values, aliases):
    """Treat menu aliases and their normalized, banked settings as one input."""
    normalized = {}
    for key, value in values.items():
        if key in aliases:
            domain = aliases[key]
            graph.require(value in domain['values'], f'unlisted token: {key}={value}')
            key, value = domain['input'], domain.get('mapping', {}).get(value, value)
        graph.require(key not in normalized or normalized[key] == value,
                      'inconsistent field: '+key)
        normalized[key] = value
    return normalized


def route(events, raw_events, name):
    """Expand known equivalent edge channels without replaying the edge."""
    routed = dict(raw_events)
    if name in STANDBY_EXPIRY or any(v in STANDBY_EXPIRY for v in routed.values()):
        graph.require(not name or name in STANDBY_EXPIRY, 'conflicting standby event')
        name = 'standby_expired'
        routed = {k: name if v in STANDBY_EXPIRY else v for k,v in routed.items()}
    if name:
        graph.require(any(name in domain for field, domain in events.items() if field not in EDGES)
                      or name in BANK_ACTIONS, 'unknown event: '+name)
        aliases = {'lens_removed': 'lens_detached', 'lens_detached': 'lens_removed'}
        for key, domain in events.items():
            # The photo channel names a fired shutter, not a released button.
            if name == 'shutter_released' and key == 'photo_event':
                continue
            token = name if name in domain else aliases.get(name)
            if key == 'event' or (key not in EDGES and token in domain):
                graph.require(key not in routed or routed[key] == token, 'conflicting edge: '+key)
                routed[key] = name if key == 'event' and token is None else token
    if name in BANK_ACTIONS:
        action = BANK_ACTIONS[name]
        graph.require(routed.get('camera_user_setup_action', action) == action,
                      'conflicting bank action')
        routed['camera_user_setup_action'] = action
    return routed


# Only reviewed, non-circular consequences can supply new premises.
# Values here are effective constraints, not writes to saved preferences.
FORCED = {
    'photo_wireless_flash_mode': 'photo_wireless_flash_mode',
    'photo_remote_control_option': 'photo_remote_control_option',
    'photo_shutter_release': 'photo_shutter_release',
    'shutter_release': 'photo_shutter_release',
    'fixed_area': 'area',
    'fixed_quality': 'quality',
    'photo_image_area_effect': 'photo_image_area_effect',
    'photo_shutter_type': 'photo_shutter_type',
}
EXCLUSIVE = {
    'photo_hdr': 'on', 'photo_multiple_exposure': 'active', 'photo_focus_shift': 'active',
    'photo_interval_timer': 'active', 'photo_time_lapse': 'active',
}
RELATIONAL = {'photo_playback_next', 'photo_focus_point_next', 'next_file_number_source'}
CONTEXTUAL = {'photo_exposure_compensation_next', 'camera_power_next', 'photo_memo_next',
              'tracking_af_point_next', 'playback_zoom_next', 'camera_user_setup_next',
              *(key for key, _, _ in RESET_EFFECTS)}


def consequence_types(rules, build):
    """Expose every next-field disposition; unknown additions generate tasks."""
    for rid, rule in rules.items():
        if build not in rule['targets']:
            continue
        for key in rule['then']:
            if key in FORCED:
                yield rid, key, 'effective', FORCED[key]
            elif key in WRITES:
                yield rid, key, 'write', WRITES[key]
            elif key.startswith('next_') or key.endswith('_next'):
                kind = 'contextual' if key in CONTEXTUAL else 'relation' if key in RELATIONAL else 'unmapped'
                yield rid, key, kind, None


def evaluate(rules, state, build, edge=None):
    query = {key: value for key, value in state.items() if key not in LOCAL}
    query.update(edge or {})
    if not query:
        return behavior.evaluate(rules, {}, build)
    base = behavior.transition(rules, query, build)
    effects = base['effects']
    # Do not silently decide which of two incompatible active modes won.
    incompatible = {k: base['reasons'][k]['unavailable'] for k, token in EXCLUSIVE.items()
                    if query.get(k) == token and effects.get(k) == 'unavailable'}
    if incompatible:
        raise ValueError('incompatible active settings: '+', '.join(sorted(incompatible)))
    # Re-match only audited effective coordinates. In particular a controller
    # can select combined AWL, which in turn constrains the group control.
    # Rebuild from the original query each pass so a stale conclusion cannot
    # become its own premise. Reject cycles and competing forced values.
    original = dict(query)
    result = base
    for _ in range(len(FORCED) + 1):
        forced = {}
        for key, field in FORCED.items():
            graph.require(key not in result['conflicts'], 'conflicting consequence: '+key)
            if key not in result['effects']:
                continue
            value = result['effects'][key]
            entry = forced.setdefault(field, dict(value=value, previous=original.get(field), rules=[]))
            graph.require(value == entry['value'], 'incompatible overrides: '+field)
            entry['rules'].extend(result['reasons'][key][value])
        constrained = original | {field:item['value'] for field,item in forced.items()}
        if constrained == query:
            break
        query = constrained
        result = behavior.transition(rules, query, build)
    else:
        raise ValueError('non-stable forced consequences')
    if forced:
        result['forced'] = forced
    if result['effects'].get('combination') == 'blocked':
        # A movie exclusion is not a reason to skip an independent photo
        # constraint. Only withhold dependent movie claims after rematching.
        for key in ('nominal_width_mm', 'nominal_height_mm', 'max_mbps', 'raw_table',
                    'movie_midrange_sharpening_format_condition', 'movie_frame_size_rate_icon_star'):
            result['effects'].pop(key, None)
            result['reasons'].pop(key, None)
    return result


def invalidate(previous, state, explicit):
    changed = {key for key in previous.keys() | state.keys()
               if previous.get(key) != state.get(key)}
    # A mode/selector change does not prevent applying its documented stop
    # edge, evaluated against the pre-transition recording state below.
    for field, dependencies in INVALIDATED_BY.items():
        if dependencies & changed and field not in explicit:
            state.pop(field, None)


def apply_writes(state, result):
    writes = {}
    for output, value in result['effects'].items():
        if output == 'standby_next' and any(
            result['effects'].get(key) in ('blocked', 'unsupported', 'unavailable', 'off')
            for key in ('remote_controller_use', 'remote_controller_simultaneous_link',
                        'camera_mll7_options', 'camera_builtin_bluetooth')
        ):
            continue
        if output not in WRITES:
            continue
        field = WRITES[output]
        graph.require(field not in writes or writes[field] == value,
                      'inconsistent transition for '+field)
        writes[field] = value
    state.update(writes)
    return writes


def update_bank(state, result, edge, banks, missing):
    effects = result['effects']
    bank = edge.get('camera_user_setup_target')
    if effects.get('camera_user_setup_destination') == 'selected_mode_dial_bank':
        banks[bank] = {key: state[key] for key in sorted(BANK_FIELDS & state.keys())}
    if effects.get('camera_user_setup_next') == 'bank_defaults':
        banks[bank] = {'photo_exposure_mode': effects['user_settings_reset_exposure_mode']}
    if effects.get('user_settings_action') == 'recall_saved_bank':
        bank = state['user_mode']
        # A partial bank replaces knowledge of this subset. Missing values
        # are not restored from the current working mode or factory defaults.
        for key in BANK_FIELDS:
            state.pop(key, None)
        state.update(banks.get(bank, {}))
        if bank not in banks:
            missing.append('saved_bank:'+bank)


def update_focus(previous, state, result, names, stored, position_at_power_off, missing):
    effects = result['effects']
    if names & LENS_INTERRUPTS or any(
        key in previous and previous.get(key) != state.get(key) for key in ('lens', 'lens_type')
    ):
        stored = None
        for key in ('focus_position', 'camera_focus_position_source',
                    'focus_lock', 'focus_lock_source', 'exposure_lock'):
            state.pop(key, None)
    if names & HARD_INTERRUPTS:
        for key in ('focus_position', 'camera_focus_position_source',
                    'focus_lock', 'focus_lock_source', 'exposure_lock'):
            state.pop(key, None)
    if 'power_off' in names:
        stored = position_at_power_off if effects.get('camera_focus_position_saved') == 'yes' else None
    if effects.get('camera_focus_position_source') == 'saved_position':
        # The manual explicitly allows drift: publish the qualitative source
        # and saved token, not a restored current position.
        state['camera_focus_position_source'] = 'saved_position'
        if stored is None:
            missing.append('saved_focus_position')
    if effects.get('tracking_af_point_next') == 'pre_tracking_point':
        state.pop('tracking_af_point', None)
        point = state.pop('pre_tracking_point', None)
        if point is None:
            missing.append('pre_tracking_point')
        else:
            state['tracking_af_point'] = point
    if effects.get('focus_lock') == 'active':
        state['focus_lock'] = 'active'
        if 'subselector_center_held' in names:
            state['focus_lock_source'] = 'subselector_center'
    if effects.get('exposure_lock') == 'active':
        state['exposure_lock'] = 'active'
    if (effects.get('focus_lock_next') == 'active' and 'shutter_half_press' in names
            and state.get('focus_lock_source') != 'subselector_center'):
        state['focus_lock_source'] = 'shutter_half_press'
    if effects.get('focus_lock_next') == 'inactive':
        source = state.pop('focus_lock_source', None)
        if source == 'shutter_half_press':
            state.pop('photo_focus_result', None)
    return stored


def apply_contextual_writes(state, result, missing):
    """Apply non-literal next effects, never guess an underlying identity."""
    effects = result['effects']
    if effects.get('photo_hdr_next') == 'off':
        state['photo_hdr_mode'] = 'off'
    if effects.get('playback_zoom_next') == 'cancelled':
        state['playback_zoom'] = 'inactive'
    if effects.get('photo_exposure_compensation_next') == 'zero':
        state['photo_exposure_compensation'] = 'zero'
    if effects.get('photo_memo_next') == 'deleted':
        state['photo_memo_present'] = 'no'
    if effects.get('remote_other_network_connections_next') == 'disconnected':
        if state.get('wifi_pc_connection') == 'connected':
            state['wifi_pc_connection'] = 'disconnected'
    for effect, fields, sources in RESET_EFFECTS:
        if effects.get(effect) == 'defaults':
            defaults = {field: effects[key] for field, key in sources.items() if key in effects}
            for field in sorted((state.keys() & fields) - defaults.keys()):
                state.pop(field)
                # Raw frame coordinates are just another view of frame_mode.
                if field not in {'size', 'fps', 'slow'} or 'frame_mode' not in defaults:
                    missing.append('default:'+field)
            if 'file_number_sequence' in defaults and 'file_number_sequence_next' in effects:
                graph.require(defaults['file_number_sequence'] == effects['file_number_sequence_next'],
                              'conflicting file-number sequence changes')
            state.update(defaults)
    # "retained" is not a new token. "Preceding", "following",
    # "opposite_edge" and number sources are relations, not exact values.


def reconcile_effective(rules, state, build, edge=None):
    """Contradicted runtime premises cannot feed another documentary rule."""
    if state.get('remote_power') == 'off':
        state.pop('remote_link', None)
        if state.get('remote_led') != 'off':
            state.pop('remote_led', None)
    result = evaluate(rules, state, build, edge)
    effects = result['effects']
    crop = result.get('forced', {}).get('photo_image_area_effect')
    if crop and crop['previous'] not in (None, crop['value']):
        # The observation is stale. Never resurrect it when the DX lens leaves.
        state.pop('photo_image_area_effect', None)
    removed = [key for key in result.get('withdrawn', {})
               if key in ('active_tone','photo_flicker_reduction_effect')]
    if (effects.get('camera_builtin_wifi') == 'off'
            or effects.get('wifi_pc_connection') == 'disabled'):
        removed.extend(('wifi_pc_connection','camera_builtin_wifi'))
    if (effects.get('camera_builtin_bluetooth') == 'off'
            or effects.get('remote_controller_use') == 'blocked'
            or effects.get('remote_controller_simultaneous_link') == 'unsupported'
            or state.get('wifi_pc_connection') == 'connected'
            or state.get('network_peer_connected') in ('computer','smart_device')):
        removed.extend(('remote_link','remote_led','remote_state'))
    if effects.get('hdmi_available') == 'no' and state.get('hdmi') == 'active':
        removed.append('hdmi')
    if ('hdmi' in removed or state.get('hdmi') in ('off', 'inactive', 'disconnected')
            or effects.get('combination') == 'blocked'):
        removed.append('active_tone')
    if effects.get('electronic_vr') == 'off':
        removed.append('active_evr')
    changed = False
    for field in removed:
        changed |= state.pop(field, None) is not None
    if changed:
        withdrawn = result.get('withdrawn', {})
        result = evaluate(rules, state, build, edge)
        if withdrawn:
            result['withdrawn'] = withdrawn | result.get('withdrawn', {})
    # "Ready" is a supplied premise, not evidence that an unknown HDMI
    # context permits a targeted card start.
    if (state.get('state') == 'ready' and state.get('target') == 'card'
            and 'hdmi' not in state and result['effects'].get('next_state') == 'recording'):
        result['unresolved'] = ['effective_hdmi_state']
        result['withheld'] = result['reasons'].pop('next_state')
        del result['effects']['next_state']
    return result


def sequence(rules, build, payload):
    """Evaluate simultaneous patches and one-shot edges, then retain scoped state."""
    graph.fields(payload, ('steps',), ('initial',))
    steps = graph.array(payload['steps'])
    events = event_domains(rules)
    domains = [item for item in behavior.read('domains.json') if 'kind' not in item]
    premise_fields = {key for rule in rules.values() for key in rule['when']}
    aliases = {item['parameter']: item for item in domains if 'values' in item
               and item.get('input') in BANK_FIELDS and item['parameter'] not in premise_fields}
    source = payload.get('initial', {})
    validate_values(source, events)
    graph.require(not source.keys() & events.keys(), 'initial state cannot contain events')
    state = normalize_bank_aliases(source, aliases)
    initial = reconcile_effective(rules, state, build)
    known_fields = premise_fields | {item['parameter'] for item in domains}
    known_fields |= LOCAL | set(WRITES.values()) | {'pc_request', 'target'}
    banks, history = {}, []
    stored_focus = None

    for number, step in enumerate(steps, 1):
        try:
            graph.fields(step, (), ('set', 'unset', 'event'))
            changes = step.get('set', {})
            validate_values(changes, events)
            unset = graph.array(step.get('unset', []))
            for field in unset:
                graph.string(field)
            # Validate misspelled unset keys even when they are absent.
            graph.require(set(unset) <= known_fields, 'unknown unset premise')
            unset = [aliases[key]['input'] if key in aliases else key for key in unset]
            changes = normalize_bank_aliases(changes, aliases)
            graph.require(len(unset) == len(set(unset)), 'duplicate unset premise')
            graph.require(not changes.keys() & set(unset), 'set and unset overlap')
            name = graph.string(step['event']) if 'event' in step else changes.get('event')
            graph.require(changes.get('event', name) == name, 'conflicting edge:event')
            edges = route(events, {key: changes[key] for key in changes.keys() & events.keys()
                                   if key != 'event'}, name)
            names = {value for key, value in edges.items() if key not in EDGES}

            previous = state
            state = {key: value for key, value in previous.items() if key not in unset}
            explicit = changes.keys() - events.keys()
            state.update({key: changes[key] for key in explicit})
            if 'camera_user_setup_action' in edges:
                graph.require(edges.get('camera_user_setup_target') in BANKS,
                              'user settings action needs a bank target')
            if name == 'recall_user_settings':
                graph.require(state.get('user_mode') in BANKS, 'recall needs a U1–U3 mode')
            invalidate(previous, state, explicit)
            # A new prompt is not a confirmation. Never carry a selection
            # over into another prompt or an unrelated event.
            if names - {'delete_button_press'} or state.get('image_protection') == 'on':
                state.pop('photo_delete_prompt', None)
            if 'photo_delete_prompt' not in state:
                state.pop('photo_delete_choice', None)
            position_at_power_off = state.get('focus_position')
            if names & HARD_INTERRUPTS:
                for key in ('state', 'standby', 'hdmi', 'active_tone', 'active_evr',
                            'remote_link', 'remote_led'):
                    if key not in explicit:
                        state.pop(key, None)
                if 'power_off' in names:
                    state['power_switch'] = 'off'
                elif 'power_on' in names:
                    state['power_switch'] = 'on'

            query = dict(state)
            # A mode change is a stopped-recording edge, not a new ready state.
            if name in ('mode_change', 'switch_photo') and previous.get('state') == 'recording':
                query['state'] = previous['state']
            cycle = None
            if 'power_on' in names and previous.get('power_switch') == 'off':
                cycle = evaluate(rules, query, build, route(events, {}, 'power_cycle'))
                query.update(apply_writes(state, cycle))
            event_result = reconcile_effective(rules, query, build, edges)
            if cycle:
                event_result['power_cycle'] = cycle
            for key in ('photo_image_area_effect', 'hdmi', 'active_tone', 'active_evr', 'remote_link', 'remote_led',
                        'remote_state', 'wifi_pc_connection', 'camera_builtin_wifi',
                        'photo_flicker_reduction_effect'):
                if key not in query:
                    state.pop(key, None)
            if 'photo_delete_copy_scope' in event_result['effects']:
                # The same button confirms the existing prompt, not a second
                # opening on the same captured image. This is UI scope only.
                for part in ('effects', 'reasons'):
                    event_result[part].pop('photo_delete_prompt', None)
                state.pop('photo_delete_prompt', None)
                state.pop('photo_delete_choice', None)
            writes = apply_writes(state, event_result)
            if (names & STANDBY_EXPIRY and 'standby' not in explicit
                    and 'standby' not in writes
                    and event_result['effects'].get('photo_standby_expiry') != 'blocked'):
                state['standby'] = 'expired'
            if writes.get('hdmi') == 'off' and names & STANDBY_EXPIRY:
                state.pop('active_tone', None)
                state.pop('active_evr', None)
            if writes.get('mode') not in (None, previous.get('mode')):
                invalidate(previous, state, set(writes))
            if writes.get('remote_state') in ('off', 'pairing'):
                state.pop('remote_link', None)
            if writes.get('remote_state') == 'pairing' and 'remote_led' not in writes:
                state.pop('remote_led', None)
            if writes.get('remote_state') == 'off':
                state['remote_power'] = 'off'
            if event_result['effects'].get('file_counter_memory') == 'save_current':
                state['saved_file_number'] = 'present'
            if event_result['effects'].get('camera_power_next') == 'off':
                for key in ('state', 'standby', 'hdmi', 'active_tone', 'active_evr',
                            'remote_link', 'remote_led'):
                    state.pop(key, None)

            missing = []
            apply_contextual_writes(state, event_result, missing)
            update_bank(state, event_result, edges, banks, missing)
            if event_result['effects'].get('user_settings_action') == 'recall_saved_bank':
                invalidate(previous, state, BANK_FIELDS)
            stored_focus = update_focus(previous, state, event_result, names, stored_focus,
                                        position_at_power_off, missing)
            if names & LENS_INTERRUPTS:
                for key in ('lens', 'lens_type', 'photo_lens_format', 'photo_image_area_effect'):
                    state.pop(key, None)
            current = reconcile_effective(rules, state, build)
            # Do not infer restored hardware settings from the removal of
            # an override. The request remains available as a scenario input.
            old_forced = (history[-1]['current'] if history else initial).get('forced', {})
            released = sorted(old_forced.keys() - current.get('forced', {}).keys())
            history.append(dict(
                step=number, before=previous, transition=event_result, current=current, after=state,
                changed={key: value for key, value in state.items() if previous.get(key) != value},
                removed=sorted(previous.keys() - state.keys()), released_overrides=released, unknown=missing,
            ))
        except (ValueError, KeyError, TypeError) as error:
            raise ValueError(f'step {number}: {error}') from error
    return dict(build=build, evidence='documented', initial=initial, steps=history,
                final=state, saved_user_settings=banks, saved_focus_position=stored_focus)


# Contextual outputs describe an operation, not a value to copy. Seed distinct
# state and check the resulting field independently of the write handlers.
CONTEXT_CASES = {
    ('photo_exposure_compensation_next', 'retained'):
        ({'photo_exposure_compensation': 'prior'}, 'photo_exposure_compensation', 'prior'),
    ('photo_exposure_compensation_next', 'zero'):
        ({'photo_exposure_compensation': 'prior'}, 'photo_exposure_compensation', 'zero'),
    ('tracking_af_point_next', 'pre_tracking_point'):
        ({'pre_tracking_point': 'saved', 'tracking_af_point': 'now'}, 'tracking_af_point', 'saved'),
    ('camera_power_next', 'off'): ({'state': 'ready'}, 'state', None),
    ('photo_memo_next', 'deleted'): ({}, 'photo_memo_present', 'no'),
    ('playback_zoom_next', 'retained'): ({}, 'playback_zoom', 'active'),
    ('playback_zoom_next', 'cancelled'): ({}, 'playback_zoom', 'inactive'),
    ('movie_shooting_settings_next', 'defaults'):
        ({'frame_mode': '2160p60'}, 'frame_mode', '1080p60'),
    ('camera_custom_settings_next', 'defaults'):
        ({'file_number_sequence': 'off'}, 'file_number_sequence', 'on'),
    ('camera_user_setup_next', 'bank_defaults'): ({}, 'photo_exposure_mode', 'p'),
}


def sequence_cases(rules, build):
    """Run no-trigger → trigger → quiet controls for each annotated consequence."""
    events = event_domains(rules)
    handlers = defaultdict(list)
    for rid, key, kind, field in consequence_types(rules, build):
        graph.require(kind != 'unmapped', rid + ': unclassified transition ' + key)
        handlers[rid].append((key, kind, field))
    subset = {rid: rules[rid] for rid in handlers}
    for rule, premises, positive in behavior.checks(subset, build):
        if not positive:
            continue
        rid = rule['id']
        # Withhold the entire one-shot edge (including bank target). For a
        # level-sensitive rule, delay one required input instead.
        trigger = premises.keys() & events.keys() or {next(iter(premises))}
        patch = {k:v for k,v in premises.items() if k in trigger}
        for key, kind, field in handlers[rid]:
            value = rule['then'][key]
            seed, expected = {}, value
            if kind == 'contextual':
                seed, field, expected = CONTEXT_CASES[key, value]
            initial = seed | {k:v for k,v in premises.items() if k not in trigger}
            payload = dict(initial=initial, steps=[{}, {'set':patch}, {}])
            replay = sequence(rules, build, payload)
            before, active, quiet = replay['steps']

            def fired(step):
                return rid in step['transition']['reasons'].get(key, {}).get(value, [])

            label = f'{rid}:{key} {patch}'
            graph.require(not fired(before), label + ': premature')
            graph.require(fired(active) and active['transition']['effects'].get(key) == value,
                          label + ': missing or conflicting effect')
            if trigger & events.keys():
                graph.require(not fired(quiet), label + ': repeated edge')
            if kind == 'effective':
                view = active['transition'] if trigger & events.keys() else active['current']
                actual = view.get('forced', {}).get(field, {}).get('value')
            elif key == 'camera_user_setup_next':
                actual = replay['saved_user_settings'].get(patch['camera_user_setup_target'], {}).get(field)
            elif kind == 'relation':
                # No inferred absolute file number, focus coordinate or image.
                actual = active['transition']['effects'][key]
            else:
                actual = active['after'].get(field)
            graph.require(actual == expected, label + ': wrong postcondition')
            if kind == 'write':
                graph.require(before['after'].get(field) == initial.get(field),
                              label + ': changed before trigger')
                graph.require(quiet['after'].get(field) == expected, label + ': lost after trigger')
            yield dict(build=build, rule=rid, effect=key, kind=kind, source=rule['source'],
                       scenario=payload, outcome=value, field=field, expected=expected,
                       actual=actual, one_shot=bool(trigger & events.keys()))
