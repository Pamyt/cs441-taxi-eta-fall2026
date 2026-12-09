"""Make the scratch copy of run_final_evaluation.py: synthetic download record, optional simulated crash."""
import sys
source, target, size, digest, crash = sys.argv[1:6]
text = open(source, encoding='utf-8').read()
old_bytes = "    'bytes': 73542954,\n    'sha256': '1bea7f5b09c744414451fa7fef09fbc5a393ffb1621c859be6ba0df23a14e1b6',\n"
new_bytes = f"    'bytes': {size},\n    'sha256': '{digest}',\n"
assert text.count(old_bytes) == 1
text = text.replace(old_bytes, new_bytes)
if crash == 'crash':
    anchor = "        log('SAMPLE', json.dumps(sampling_stats))\n"
    assert text.count(anchor) == 1
    text = text.replace(anchor, anchor + "        if not dry:\n            raise RuntimeError('SCRATCH TEST: simulated technical failure after reading the test file')\n")
open(target, 'w', encoding='utf-8').write(text)
print('wrote', target, 'crash' if crash == 'crash' else 'no crash')
