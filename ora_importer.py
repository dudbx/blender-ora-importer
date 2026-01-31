bl_info = {
    "name": "ORA Nested Importer (5.0 Fix)",
    "author": "Gemini & User",
    "version": (2, 0),
    "blender": (5, 0, 0),
    "location": "Sequencer > Add > ORA Pro Import",
    "description": "针对 5.0 架构优化的 ORA 导入器，支持嵌套、预读取及自动解决 API 冲突。",
    "category": "Import-Export",
}

import bpy
import zipfile
import os
import tempfile
import shutil
import xml.etree.ElementTree as ET
from bpy_extras.io_utils import ImportHelper

class SEQUENCER_OT_ora_ultimate(bpy.types.Operator, ImportHelper):
    """一键导入 ORA 分层并自动打包 Meta"""
    bl_idname = "sequencer.ora_ultimate"
    bl_label = "选择 ORA 文件"
    bl_options = {'REGISTER', 'UNDO'}

    filename_ext = ".ora"

    def execute(self, context):
        scene = context.scene
        # 5.0 强制画布检查
        if not scene.sequence_editor:
            scene.sequence_editor_create()
        sed = scene.sequence_editor

        # 1. 准备临时目录
        temp_dir = os.path.join(tempfile.gettempdir(), "ora_final_50")
        if os.path.exists(temp_dir): shutil.rmtree(temp_dir)
        os.makedirs(temp_dir)

        try:
            with zipfile.ZipFile(self.filepath, 'r') as z:
                z.extractall(temp_dir)

            root = ET.parse(os.path.join(temp_dir, 'stack.xml')).getroot()
            start_f = scene.frame_current
            duration = 150 # 默认长度

            # 2. 核心：递归导入与打包逻辑
            def process_stack(stack_node, channel):
                members = []
                # 倒序处理以匹配 ORA 的渲染层级
                nodes = list(stack_node)
                nodes.reverse()

                for node in nodes:
                    if node.tag == 'layer':
                        src = node.attrib.get('src', '')
                        if not src: continue
                        img_path = os.path.abspath(os.path.join(temp_dir, src))
                        
                        if os.path.exists(img_path):
                            # 使用最稳健的 Ops 注入法插入图片
                            vse_area = next((a for a in context.screen.areas if a.type == 'SEQUENCE_EDITOR'), None)
                            with context.temp_override(area=vse_area):
                                bpy.ops.sequencer.image_strip_add(
                                    directory=os.path.dirname(img_path),
                                    files=[{"name": os.path.basename(img_path)}],
                                    frame_start=start_f,
                                    channel=channel
                                )
                                strip = context.active_strip
                                strip.name = node.attrib.get('name', 'Layer')
                                strip.frame_final_duration = duration
                                strip.blend_type = 'ALPHA_OVER'
                                strip.transform.offset_x = int(node.attrib.get('x', 0))
                                strip.transform.offset_y = -int(node.attrib.get('y', 0))
                                members.append(strip)
                                channel += 1
                    
                    elif node.tag == 'stack':
                        # 递归处理子文件夹
                        sub_meta, next_channel = process_stack(node, channel)
                        if sub_meta:
                            members.append(sub_meta)
                        channel = next_channel

                # 3. 将当前层级的所有成员打包为 Meta
                if members:
                    bpy.ops.sequencer.select_all(action='DESELECT')
                    for m in members:
                        m.select = True
                    sed.active_strip = members[0]
                    
                    vse_area = next((a for a in context.screen.areas if a.type == 'SEQUENCE_EDITOR'), None)
                    with context.temp_override(area=vse_area):
                        bpy.ops.sequencer.meta_make()
                        meta = context.active_strip
                        meta.name = stack_node.attrib.get('name', 'Group')
                        meta.frame_final_duration = duration
                        return meta, channel
                
                return None, channel

            # 执行主逻辑
            top_stack = root.find('stack')
            process_stack(top_stack, 1)

            # 4. 预读取与扫尾
            sed.use_prefetch = True
            bpy.ops.sequencer.select_all(action='DESELECT')
            
            self.report({'INFO'}, "ORA 嵌套导入成功并已开启预读取！")
            return {'FINISHED'}

        except Exception as e:
            self.report({'ERROR'}, f"错误: {str(e)}")
            return {'CANCELLED'}

def menu_func(self, context):
    self.layout.operator_context = 'INVOKE_DEFAULT'
    self.layout.operator(SEQUENCER_OT_ora_ultimate.bl_idname, icon='FILE_PARENT', text="ORA Pro 嵌套导入")

def register():
    bpy.utils.register_class(SEQUENCER_OT_ora_ultimate)
    bpy.types.SEQUENCER_MT_add.append(menu_func)

def unregister():
    bpy.utils.unregister_class(SEQUENCER_OT_ora_ultimate)
    bpy.types.SEQUENCER_MT_add.remove(menu_func)

if __name__ == "__main__":
    register()
