"""Literal trusted profile routes for TMM's four permanent targets."""
KEYS={'main':'main','integration':'test/full-integration','progression':'dev/progression','art':'dev/art'}

def paths(key,repository):
    if key and (repository!='heatwaveqc/Too-Much-Magic-Modpack' or key not in KEYS):
        raise ValueError('unsupported trusted target profile')
    suffix='-'+key if key else ''
    return ('.github/native-clean'+suffix+'.json','.github/integration-policy'+suffix+'.json',
            '.github/integration-qa'+suffix+'.json','docs/repository-settings.md',
            '.github/workflows/native-clean'+suffix+'.yml')

def key_for(caller,repository):
    if caller=='native-clean.yml':return ''
    for key in KEYS:
        if caller=='native-clean-'+key+'.yml':
            paths(key,repository)
            return key
    raise ValueError('unsupported trusted caller')
