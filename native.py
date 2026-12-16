import zipfile,io,json,uuid,xml.etree.ElementTree as E
import numpy as np
from pathlib import Path
N='http://schemas.microsoft.com/3dmanufacturing/core/2015/02'; P='http://schemas.microsoft.com/3dmanufacturing/production/2015/06'; R='http://schemas.openxmlformats.org/package/2006/relationships'
E.register_namespace('',N); E.register_namespace('p',P)

# Filament option categories are documented by the official Bambu Studio source:
# https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/Preset.cpp
# https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/PrintConfig.cpp
# https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/PresetBundle.cpp
# These are configuration field names, not logo/brand-specific geometry rules.
FILAMENT_VARIANT_KEYS = frozenset({
    'filament_adaptive_volumetric_speed', 'filament_bridge_speed',
    'filament_cooling_before_tower', 'filament_deretraction_speed',
    'filament_enable_overhang_speed', 'filament_extruder_variant', 'filament_flow_ratio',
    'filament_flush_temp', 'filament_flush_temp_fast', 'filament_flush_volumetric_speed',
    'filament_long_retractions_when_cut', 'filament_max_volumetric_speed',
    'filament_overhang_1_4_speed', 'filament_overhang_2_4_speed', 'filament_overhang_3_4_speed',
    'filament_overhang_4_4_speed', 'filament_overhang_totally_speed',
    'filament_pre_cooling_temperature', 'filament_pre_cooling_temperature_nc',
    'filament_preheat_temperature_delta', 'filament_ramming_travel_time',
    'filament_ramming_travel_time_nc', 'filament_ramming_volumetric_speed',
    'filament_ramming_volumetric_speed_nc', 'filament_retract_before_wipe',
    'filament_retract_length_nc', 'filament_retract_length_toolchange',
    'filament_retract_restart_extra', 'filament_retract_restart_extra_toolchange',
    'filament_retract_when_changing_layer', 'filament_retraction_distances_when_cut',
    'filament_retraction_length', 'filament_retraction_minimum_travel',
    'filament_retraction_speed', 'filament_wipe', 'filament_wipe_distance', 'filament_z_hop',
    'filament_z_hop_types', 'long_retractions_when_ec', 'nozzle_temperature',
    'nozzle_temperature_initial_layer', 'override_process_overhang_speed',
    'retraction_distances_when_ec', 'slow_down_min_speed', 'volumetric_speed_coefficients',
})

FILAMENT_VALUE_KEYS = frozenset({
    'activate_air_filtration', 'additional_cooling_fan_speed', 'additional_fan_full_speed_layer',
    'chamber_temperatures', 'circle_compensation_speed', 'close_additional_fan_first_x_layers',
    'close_fan_the_first_x_layers', 'close_optional_fan_first_x_layers',
    'complete_print_exhaust_fan_speed', 'cool_plate_temp', 'cool_plate_temp_initial_layer',
    'cooling_perimeter_transition_distance', 'cooling_slowdown_logic', 'counter_coef_1',
    'counter_coef_2', 'counter_coef_3', 'counter_limit_max', 'counter_limit_min',
    'default_filament_colour', 'diameter_limit', 'during_print_exhaust_fan_speed',
    'effect_plate_temp', 'effect_plate_temp_initial_layer', 'enable_overhang_bridge_fan',
    'enable_pressure_advance', 'eng_plate_temp', 'eng_plate_temp_initial_layer',
    'fan_cooling_layer_time', 'fan_max_speed', 'fan_min_speed', 'fins_extrude_safe_temp',
    'first_x_layer_fan_speed', 'first_x_layer_optional_fan_speed',
    'first_x_layer_part_fan_speed', 'full_fan_speed_layer', 'hole_coef_1', 'hole_coef_2',
    'hole_coef_3', 'hole_limit_max', 'hole_limit_min', 'hot_plate_temp',
    'hot_plate_temp_initial_layer', 'impact_strength_z', 'ironing_fan_speed',
    'min_temperature_when_ec', 'no_slow_down_for_cooling_on_outwalls',
    'nozzle_temperature_range_high', 'nozzle_temperature_range_low',
    'optional_cooling_fan_speed', 'optional_fan_full_speed_layer', 'overhang_fan_speed',
    'overhang_fan_threshold', 'overhang_threshold_participating_cooling', 'pre_start_fan_time',
    'pressure_advance', 'reduce_fan_stop_start_freq', 'slow_down_for_layer_cooling',
    'slow_down_layer_time', 'supertack_plate_temp', 'supertack_plate_temp_initial_layer',
    'temperature_vitrification', 'textured_plate_temp', 'textured_plate_temp_initial_layer',
})

def resize_filament_settings(settings, count):
    """Keep the first three standard-material slots; expand the fourth for logos.

    This archived template has per-filament arrays left at four slots despite a
    seven-colour palette. Use the option schema, not arbitrary array lengths:
    nozzle temperatures are variant rows, plate temperatures are filament rows.
    Variable-length drying-device settings have no saved group boundaries in
    this old template and are kept intact for a future device-profile review.
    """
    original_count = len(settings['filament_colour'])
    if original_count < 4 or count < 4:
        raise ValueError('打印模板必须包含三个标准件色槽及至少一个 Logo 色槽')
    variants = settings.get('filament_extruder_variant', [])
    if not variants or len(variants) % original_count:
        raise ValueError('打印模板的耗材喷头配置分组不完整')
    rows_per_slot = len(variants) // original_count

    def resize_rows(values, rows):
        if len(values) < rows * 4 or len(values) % rows:
            # A single uniform default can safely populate all material slots.
            if values and all(value == values[0] for value in values):
                return values[:1] * (count * rows)
            raise ValueError('打印模板的耗材参数数量不完整')
        return values[:3 * rows] + values[3 * rows:4 * rows] * (count - 3)

    for key, value in list(settings.items()):
        if not isinstance(value, list) or key.startswith('filament_dev_'):
            continue
        if key in FILAMENT_VARIANT_KEYS:
            settings[key] = resize_rows(value, rows_per_slot)
        elif key in FILAMENT_VALUE_KEYS or (
                key.startswith('filament_') and key != 'filament_self_index'
                and len(value) in (4, original_count)):
            settings[key] = resize_rows(value, 1)
    # Variant rows must identify their own material, rather than all pointing
    # at slot 1 as the legacy template did.
    settings['filament_self_index'] = [
        str(i + 1) for i in range(count) for _ in range(rows_per_slot)
    ]

def t(x):return '{'+N+'}'+x
def uid():return str(uuid.uuid4())
def xml(x):return E.tostring(x,encoding='utf-8',xml_declaration=True)
def meta(x,k,v):E.SubElement(x,'metadata',key=k,value=str(v))
def export(meshes):
 with zipfile.ZipFile(Path(__file__).with_name('template.3mf')) as z:
  d=json.loads(z.read('Metadata/project_settings.config')); ct=z.read('[Content_Types].xml')
 groups=[[m] for m in meshes if m['name'] in ('Pot','Soil','Stem')]; groups.append([m for m in meshes if m['name'].startswith('Logo')]); colors=['#C9BDA4','#75452E','#54783C']+list(dict.fromkeys(m['color'] for m in groups[-1])); n=len(colors)
 resize_filament_settings(d,n)
 d['different_settings_to_system']=['initial_layer_line_width;inner_wall_line_width;internal_solid_infill_line_width;line_width;outer_wall_line_width;skeleton_infill_line_width;skin_infill_line_width;sparse_infill_line_width;support_line_width;top_surface_line_width']+['']*(n+1);d['filament_colour']=colors;d['flush_volumes_matrix']=[str(0 if i==j else 600) for i in range(n) for j in range(n)];d['flush_volumes_vector']=['140']*(2*n);d['wipe_tower_x']=['125','175'];d['wipe_tower_y']=['125','165'];d['print_sequence']='by layer';d['wall_generator']='arachne';d['top_surface_pattern']='monotonicline';d['different_settings_to_system'][0]+=';wall_generator'
 root=E.Element(t('model'),{'unit':'millimeter','requiredextensions':'p','xmlns:BambuStudio':'http://schemas.bambulab.com/package/2021'}); E.SubElement(root,t('metadata'),name='Application').text='BambuStudio-02.08.02.61';E.SubElement(root,t('metadata'),name='BambuStudio:3mfVersion').text='1'; res=E.SubElement(root,t('resources'));build=E.SubElement(root,t('build'),{'{'+P+'}UUID':uid()}); cfg=E.Element('config'); plate=E.Element('plate');meta(plate,'plater_id',1);meta(plate,'locked','false');rels=E.Element('Relationships',xmlns=R); files={}; ident='1 0 0 0 1 0 0 0 1'; idx=10
 for gi,g in enumerate(groups):
  allv=np.concatenate([np.array(m['vertices']) for m in g]);lo=allv.min(0);hi=allv.max(0);center=(lo+hi)/2;center[2]=lo[2]; pos=np.array([(55,55),(190,55),(55,190),(397.2,90)][gi]+(0,)); oid=str(idx);idx+=1; path=f'/3D/Objects/object_{oid}.model'; ob=E.SubElement(res,t('object'),{'id':oid,'type':'model','{'+P+'}UUID':uid()}); comps=E.SubElement(ob,t('components')); sub=E.Element(t('model'),{'unit':'millimeter'});sr=E.SubElement(sub,t('resources'));co=E.SubElement(cfg,'object',id=oid);meta(co,'name',g[0]['name'] if gi<3 else 'Logo flower'); slots={'Pot':2,'Soil':1,'Stem':3};meta(co,'extruder',slots.get(g[0]['name'],4));
  if gi<3:meta(co,'wall_generator','classic')
  E.SubElement(co,'metadata',face_count=str(sum(len(m['faces']) for m in g)))
  for j,m in enumerate(g):
   pid=str(idx);idx+=1;slot=slots.get(m['name'],colors.index(m['color'])+1); u=uid(); E.SubElement(comps,t('component'),{'objectid':pid,'{'+P+'}path':path,'{'+P+'}UUID':uid(),'transform':ident+' 0 0 0'});o=E.SubElement(sr,t('object'),{'id':pid,'type':'model','{'+P+'}UUID':u}); mesh=E.SubElement(o,t('mesh'));vs=E.SubElement(mesh,t('vertices'));ts=E.SubElement(mesh,t('triangles'))
   for x,y,z in np.array(m['vertices'])-center:E.SubElement(vs,t('vertex'),x=str(x),y=str(y),z=str(z))
   for a,b,c in m['faces']:E.SubElement(ts,t('triangle'),v1=str(a),v2=str(b),v3=str(c))
   part=E.SubElement(co,'part',id=pid,subtype='normal_part',uuid=u);meta(part,'name',m['name']);meta(part,'extruder',slot);meta(part,'matrix','1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1');E.SubElement(part,'mesh_stat',face_count=str(len(m['faces'])))
  E.SubElement(sub,t('build'));files[path[1:]]=xml(sub);E.SubElement(rels,'Relationship',Target=path,Id=f'rel-{gi+1}',Type='http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel');E.SubElement(build,t('item'),{'objectid':oid,'{'+P+'}UUID':uid(),'transform':ident+' '+' '.join(map(str,pos)),'printable':'1'}); inst=E.SubElement(plate,'model_instance');meta(inst,'object_id',oid);meta(inst,'instance_id',0);meta(inst,'identify_id',gi+1)
  offset=np.array([307.2 if gi==3 else 0,0]); assert np.all((lo-center+pos)[:2]-offset>10) and np.all((hi-center+pos)[:2]-offset<246)
 plate2=E.Element('plate');meta(plate2,'plater_id',2);meta(plate2,'locked','false');last=plate.findall('model_instance')[-1];plate.remove(last);plate2.append(last);meta(plate,'print_sequence','by object');meta(plate2,'print_sequence','by layer');cfg.append(plate);cfg.append(plate2); out=io.BytesIO()
 with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
  for k,v in files.items():z.writestr(k,v)
  z.writestr('[Content_Types].xml',ct);z.writestr('_rels/.rels','<Relationships xmlns="'+R+'"><Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>');z.writestr('3D/3dmodel.model',xml(root));z.writestr('3D/_rels/3dmodel.model.rels',xml(rels));z.writestr('Metadata/model_settings.config',xml(cfg));z.writestr('Metadata/project_settings.config',json.dumps(d))
 return out.getvalue()
