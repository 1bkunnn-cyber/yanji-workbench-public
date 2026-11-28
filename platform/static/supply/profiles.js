/* V0.4 task profile & dynamic field definition helpers. */
(function () {
  'use strict';
  const Y = window.YanjiSupply = window.YanjiSupply || {};

  const ACTION_META = {
    material_process: { label: '材料与工艺', kinds: ['property'] },
    params: { label: '尺寸与工艺参数', kinds: ['property'] },
    design_intent: { label: '设计意图与体验', kinds: ['design_intent'] },
    kansei: { label: '感性评价与场景', kinds: ['design_intent', 'user_feedback'] },
    expert_judgement: { label: '专家工程判断', kinds: ['expert_judgement'] },
    requirement: { label: '输入要求/约束', kinds: ['requirement'] },
    review_finding: { label: '评审/待补问题', kinds: ['review_finding'] },
  };

  function resolveProfile(ctx, activeObject) {
    const base = ctx?.profile || {
      profile_key: 'generic_neutral',
      label: '通用专业资源工作台',
      actions: ['material_process', 'params', 'design_intent', 'kansei', 'requirement', 'review_finding'],
      field_keys: ['material', 'process', 'appearance', 'param', 'semantics', 'explanation', 'target_group', 'requirement_summary'],
      allowed_record_kinds: ['property', 'design_intent', 'expert_judgement', 'user_feedback', 'requirement', 'review_finding'],
      uses_fridge_preset: false,
    };
    const isNonFridge = activeObject?.type_key === 'non_fridge' || activeObject?.type_key === 'generic';
    if (isNonFridge || (ctx?.package_category && ctx.package_category !== '冰箱')) {
      return {
        ...base,
        uses_fridge_preset: false,
        field_keys: (base.field_keys || []).filter(k => k !== 'view' && k !== 'door_state'),
      };
    }
    return base;
  }

  function getField(ctx, key) {
    return (ctx?.fields || []).find(f => f.key === key && !f.archived) || null;
  }

  async function addPackageOption(ctx, fieldKey, newValue) {
    const val = String(newValue || '').trim();
    if (!val) throw new Error('请输入要新增的选项名称');
    const fld = getField(ctx, fieldKey);
    if (!fld) throw new Error('未找到对应字段定义');
    const res = await Y.api.patchField(fld.id, {
      revision: fld.revision || 1,
      package_id: ctx.package_id,
      add_option: val,
    });
    const idx = (ctx.fields || []).findIndex(f => f.key === fieldKey);
    if (idx >= 0) ctx.fields[idx] = res.field;
    else (ctx.fields = ctx.fields || []).push(res.field);
    return res.field;
  }

  Y.profiles = { ACTION_META, resolveProfile, getField, addPackageOption };
})();
