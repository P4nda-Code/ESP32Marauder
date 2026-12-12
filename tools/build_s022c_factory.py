#!/usr/bin/env python3
"""Build the S022C factory flash bundle from Arduino's real upload properties."""
import argparse
from pathlib import Path
from installer_manifest import generate_target_manifest

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--release-date', required=True)
    parser.add_argument('--source-commit', required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    output = generate_target_manifest(
        Path('installer/targets.json'),
        'MARAUDER_CYD_S022C',
        args.build_dir,
        args.version,
        args.release_date,
        args.source_commit,
        args.output_dir,
    )
    print(output)

if __name__ == '__main__':
    main()
