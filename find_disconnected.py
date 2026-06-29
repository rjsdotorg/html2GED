#!/usr/bin/env python3
"""
find_disconnected.py

Identify individuals (or small groups) in a GEDCOM file that are not
connected to the main/largest family network.

Usage:
    python find_disconnected.py gedcom_file [--max-group-size N]

Defaults:
    --max-group-size = 100  (report groups with <= this many members)
"""

import sys
import os
import re
import argparse
from collections import defaultdict


# ---------------------------------------------------------------------------
# GEDCOM parser – extract INDI names and FAM edges
# ---------------------------------------------------------------------------

def parse_gedcom(path):
    """
    Returns:
        names  : dict  xref_id -> display name  (e.g. "@I1@" -> "Charles F. Schumacher")
        edges  : list of (xref_a, xref_b) pairs linking individuals via families
    """
    names = {}   # xref -> name string
    edges = []   # undirected links between individuals

    current_record_type = None   # 'INDI' or 'FAM'
    current_xref = None
    current_name = None

    # FAM member collection
    fam_members = []   # xref IDs of HUSB / WIFE / CHIL in current FAM

    # Regex for level-0 records
    re_level0 = re.compile(r'^0 (@\S+@) (\w+)')
    # Regex for level-1 tags that reference an xref
    re_ref_tag = re.compile(r'^1 (HUSB|WIFE|CHIL) (@\S+@)')
    # Regex for NAME tag
    re_name_tag = re.compile(r'^1 NAME (.+)')

    def flush_fam():
        """Connect all members of the current FAM to each other (star via first member)."""
        if len(fam_members) >= 2:
            anchor = fam_members[0]
            for other in fam_members[1:]:
                edges.append((anchor, other))

    def format_gedcom_name(raw_name):
        """Normalize GEDCOM NAME value while keeping surname markers (e.g. 'First /Last/')."""
        # Ensure surname markers are surrounded by spaces but keep the slashes.
        formatted = re.sub(r'\s*/([^/]+)/\s*', r' /\1/ ', raw_name.strip())
        return ' '.join(formatted.split())

    encoding = 'utf-8'
    try:
        with open(path, encoding='utf-8', errors='replace') as fh:
            lines = fh.readlines()
    except Exception as e:
        print(f"Error reading {path}: {e}", file=sys.stderr)
        sys.exit(1)

    for raw_line in lines:
        line = raw_line.rstrip('\r\n')

        m0 = re_level0.match(line)
        if m0:
            # Close previous record
            if current_record_type == 'INDI' and current_xref:
                names[current_xref] = current_name or current_xref
            elif current_record_type == 'FAM':
                flush_fam()

            current_xref = m0.group(1)
            current_record_type = m0.group(2)
            current_name = None
            fam_members = []
            continue

        if current_record_type == 'INDI':
            mn = re_name_tag.match(line)
            if mn and current_name is None:
                # Convert GEDCOM slash-delimited surname to a clean display name.
                raw = mn.group(1).strip()
                display = format_gedcom_name(raw)
                current_name = display or current_xref

        elif current_record_type == 'FAM':
            mr = re_ref_tag.match(line)
            if mr:
                fam_members.append(mr.group(2))

    # Flush final record
    if current_record_type == 'INDI' and current_xref:
        names[current_xref] = current_name or current_xref
    elif current_record_type == 'FAM':
        flush_fam()

    return names, edges


# ---------------------------------------------------------------------------
# Union-Find for connected components
# ---------------------------------------------------------------------------

class UnionFind:
    def __init__(self, items):
        self.parent = {x: x for x in items}
        self.rank   = {x: 0  for x in items}

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]  # path compression
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.rank[ra] < self.rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1

    def components(self):
        """Return dict: root -> list of members."""
        groups = defaultdict(list)
        for x in self.parent:
            groups[self.find(x)].append(x)
        return dict(groups)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description='Find individuals/groups disconnected from the main GEDCOM network.')
    parser.add_argument('gedcom',
                        help='Path to GEDCOM file')
    parser.add_argument('--max-group-size', type=int, default=100,
                        metavar='N',
                        help='Report groups with at most N members (default: 100)')
    args = parser.parse_args()

    output_lines = []

    def emit(line=''):
        output_lines.append(line)
        print(line)

    if not os.path.isfile(args.gedcom):
        print(f"File not found: {args.gedcom}", file=sys.stderr)
        sys.exit(1)

    emit(f"Parsing {args.gedcom} ...")
    names, edges = parse_gedcom(args.gedcom)
    emit(f"  {len(names):,} individuals, {len(edges):,} family links")

    uf = UnionFind(names.keys())
    for a, b in edges:
        if a in names and b in names:
            uf.union(a, b)

    components = uf.components()
    # Sort by size descending
    sorted_comps = sorted(components.values(), key=len, reverse=True)

    emit(f"  {len(sorted_comps):,} connected component(s)")
    emit()

    main_size = len(sorted_comps[0]) if sorted_comps else 0
    emit(f"Largest component: {main_size:,} people")

    # Individuals with NO family link at all appear as singletons
    small = [c for c in sorted_comps if len(c) <= args.max_group_size]
    total_small = sum(len(c) for c in small)

    emit(f"Groups with <= {args.max_group_size} members: "
         f"{len(small):,} group(s), {total_small:,} individual(s) total")
    emit()

    if not small:
        emit("No disconnected groups found.")
        results_path = os.path.join(os.getcwd(), 'results.txt')
        try:
            with open(results_path, 'w', encoding='utf-8') as out_fh:
                out_fh.write('\n'.join(output_lines) + '\n')
        except Exception as e:
            print(f"Error writing results file: {e}", file=sys.stderr)
            sys.exit(1)
        return

    # Print each small group
    emit(f"{'='*70}")
    emit(f"{'GROUP':>6}  {'SIZE':>5}  MEMBERS")
    emit(f"{'='*70}")

    # Separate singletons from multi-person groups for clarity
    singletons = [c for c in small if len(c) == 1]
    multi      = [c for c in small if len(c) >  1]

    for i, group in enumerate(multi, 1):
        member_names = sorted(names[xref] for xref in group)
        # First name on same line, rest indented.
        emit(f"  {i:>4}   {len(group):>4}  {member_names[0]}")
        for nm in member_names[1:]:
            emit(f"               {nm}")
        emit()

    if singletons:
        emit(f"--- Singletons ({len(singletons)}) ---")
        for grp in singletons:
            xref = grp[0]
            emit(f"  {xref:12s}  {names[xref]}")

    emit()
    emit("Done.")

    results_path = os.path.join(os.getcwd(), 'results.txt')
    try:
        with open(results_path, 'w', encoding='utf-8') as out_fh:
            out_fh.write('\n'.join(output_lines) + '\n')
    except Exception as e:
        print(f"Error writing results file: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
