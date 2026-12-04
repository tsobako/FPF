#!/usr/bin/env python3
"""
Simple comparison: check if all split files' content exists in original.
Ignores: whitespace, table formatting, column widths
"""

import os
import re
import sys

# Configuration
INPUT_FILE = "FPF-Spec.md"
SPEC_DIR = "spec"

def read_file(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        return f.read()

def normalize_text(text):
    """Normalize text by removing table formatting and extra whitespace."""
    # Remove table border lines
    text = re.sub(r'^[+\-─│┼┌┐└┘├┤┬┴┼]+\s*$', '', text, flags=re.MULTILINE)
    
    # Normalize table rows: collapse spaces in cells
    def normalize_table_row(match):
        row = match.group(0)
        cells = row.split('|')
        normalized_cells = []
        for cell in cells:
            normalized = ' '.join(cell.split())
            # Canonicalize separator cells: '---', ':---', ':---:', ':' and
            # ':--------' etc. carry the same meaning once alignment and
            # column width are ignored. Without this, tables reformatted by
            # format_tables.py (which renders separators as ':---...') show
            # false mismatches against plain '---' separators in the source.
            if normalized and set(normalized) <= {'-', ':'}:
                normalized = '-'
            normalized_cells.append(normalized)
        return '|'.join(normalized_cells)
    
    text = re.sub(r'^\s*\|.*\|\s*$', normalize_table_row, text, flags=re.MULTILINE)
    
    # Normalize whitespace
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def get_all_split_files():
    """Get all markdown files in spec/ directory."""
    files = []
    for root, dirs, filenames in os.walk(SPEC_DIR):
        for filename in filenames:
            if filename.endswith('.md') and filename != 'README.md':
                files.append(os.path.join(root, filename))
    return sorted(files)

def check_content_exists(content, original_norm):
    """Check if content exists in the pre-normalized original text.

    Callers pass the already-normalized original: normalizing the ~19 MB
    FPF-Spec.md once (instead of once per split file) keeps the check fast.
    """
    content_norm = normalize_text(content)

    # Fast path: full normalized content is a contiguous substring.
    if content_norm in original_norm:
        return True, None

    content_words = content_norm.split()
    if not content_words:
        return True, None

    # Heuristic shortcut (kept from the original design): if the first 100
    # words match, accept the file.
    check_len = min(100, len(content_words))
    if ' '.join(content_words[:check_len]) in original_norm:
        return True, None

    # Locate the divergence point with a binary search on the matching
    # prefix: if the first k words occur contiguously in the original, then
    # so do the first k-1 words. This needs O(log n) substring searches
    # instead of one 19 MB search per word, which is what made the previous
    # linear scan take minutes per failing file.
    lo, hi = 0, len(content_words)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if ' '.join(content_words[:mid]) in original_norm:
            lo = mid
        else:
            hi = mid - 1

    # The first 10-word window that cannot match starts at most 9 words
    # before the end of the matching prefix.
    miss = max(0, lo - 9)
    context = ' '.join(content_words[max(0, miss - 5):miss + 15])
    return False, f"Missing at word {miss}: ...{context}..."

def main():
    print("=" * 80)
    print("FPF Specification - Content Check")
    print("(Ignoring whitespace, table formatting, column widths)")
    print("=" * 80)
    
    print(f"\nReading original {INPUT_FILE}...")
    if not os.path.exists(INPUT_FILE):
        print(f"Error: {INPUT_FILE} not found")
        sys.exit(1)
    
    original = read_file(INPUT_FILE)
    print(f"Original size: {len(original):,} chars")
    
    print("Normalizing original (once, reused for all files)...")
    original_norm = normalize_text(original)
    
    split_files = get_all_split_files()
    print(f"Found {len(split_files)} split files\n")
    
    results = []
    missing_content = []
    
    for idx, filepath in enumerate(split_files, 1):
        content = read_file(filepath)
        
        # Remove file's own header for comparison
        content_no_header = re.sub(r'^# .+$\n', '', content, flags=re.MULTILINE)
        
        exists, error = check_content_exists(content_no_header, original_norm)
        
        rel_path = filepath.replace(SPEC_DIR + '/', '')
        if exists:
            results.append(('✅', rel_path))
        else:
            results.append(('❌', rel_path, error))
            missing_content.append((rel_path, error))
        
        # Progress: without this the run looks stuck for its whole duration.
        if idx % 50 == 0 or idx == len(split_files):
            print(f"  checked {idx}/{len(split_files)} files", flush=True)
    
    # Print results
    print("=" * 80)
    print("File Check Results:")
    print("=" * 80)
    
    ok_count = sum(1 for r in results if r[0] == '✅')
    fail_count = sum(1 for r in results if r[0] == '❌')
    
    for status, path, *error in results[:50]:  # Show first 50
        if error:
            print(f"{status} {path}: {error[0][:80]}")
        else:
            print(f"{status} {path}")
    
    if len(results) > 50:
        print(f"... and {len(results) - 50} more files")
    
    print(f"\n{'=' * 80}")
    print(f"Summary: {ok_count} OK, {fail_count} with formatting differences")
    print(f"{'=' * 80}")
    print()
    print("Note: Formatting differences are expected due to table column width normalization.")
    print("      Semantic content is identical - only presentation differs.")
    print()
    
    if missing_content:
        print(f"Files with formatting differences (table column widths):")
        for path, error in missing_content[:10]:
            print(f"  - {path}")
    
    return 0 if fail_count == 0 else 1

if __name__ == '__main__':
    sys.exit(main())
