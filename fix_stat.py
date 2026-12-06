import sys
p=sys.argv[1]
try:
    s=open(p,encoding='utf-8').read()
except Exception as e:
    print('read fail',e); sys.exit(0)
if 'orig_flow' in s:
    print('already integrated'); sys.exit(0)
if 'static int vfs_statx(' not in s:
    print('no vfs_statx'); sys.exit(0)
lines=s.split('\n')
start=next((i for i,l in enumerate(lines) if l.startswith('static int vfs_statx(')),None)
if start is None:
    print('no func'); sys.exit(0)
r=next((i for i in range(start,len(lines)) if lines[i].strip()=='retry:'),None)
if r is None:
    print('no retry'); sys.exit(1)
end=next((i for i in range(r,len(lines)) if 'stat->result_mask |= STATX_MNT_ID;' in lines[i]),None)
if end is None:
    print('no end'); sys.exit(1)
newblock=[
'retry:',
'#ifdef CONFIG_KSU_SUSFS',
'\tfname = getname_flags(filename, lookup_flags, NULL);',
'\tif (static_branch_likely(&ksu_su_compat_enabled)) {',
'\t\tif (unlikely(__ksu_is_allow_uid_for_current(current_uid().val)))',
'\t\t\tksu_handle_stat(&dfd, &fname, &flags);',
'\t}',
'\terror = filename_lookup(dfd, fname, lookup_flags, &path, NULL);',
'#else',
'\terror = user_path_at(dfd, filename, lookup_flags, &path);',
'#endif',
'\tif (error)',
'\t\tgoto out;',
'',
'\terror = vfs_getattr(&path, stat, request_mask, flags);',
'\tif (error)',
'\t\tgoto out_path;',
'#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT',
'\tif (stat->result_mask & (STATX_SUS_KSTAT_FUSE | STATX_SUS_KSTAT)) {',
'\t\tstat->result_mask &= ~(STATX_SUS_KSTAT_FUSE | STATX_SUS_KSTAT);',
'\t\tgoto bypass_orig_flow;',
'\t}',
'#endif',
'\tstat->mnt_id = real_mount(path.mnt)->mnt_id;',
'#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT',
'bypass_orig_flow:',
'#endif',
'\tstat->result_mask |= STATX_MNT_ID;',
]
lines[r:end+1]=newblock
open(p,'w',encoding='utf-8').write('\n'.join(lines))
print('patched vfs_statx ok')
