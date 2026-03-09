#!/usr/bin/env python3
"""
EnvSync - Environment File Management Tool

A zero-dependency Python CLI tool for syncing, comparing, validating, and managing
.env files across multiple environments.

Solve the pain of managing environment configurations across dev, staging, and production.
Never lose track of missing keys, expose secrets accidentally, or deal with configuration drift again.

Author: ATLAS (Team Brain)
For: Logan Smith / Metaphy LLC
Version: 1.0.0
Date: February 15, 2026
License: MIT

Key Features:
- Compare .env files and show differences
- Validate .env files against schemas
- Generate .env.template files (strips values)
- Sync missing keys between environments
- Scan directories for .env files
- Security checks for common issues
- Zero external dependencies (pure Python stdlib)
"""

import os
import sys
import argparse
import re
import json
import hashlib
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Set
from dataclasses import dataclass
from difflib import unified_diff
from datetime import datetime

VERSION = "1.0.0"

# ============== DATA CLASSES ==============

@dataclass
class EnvKey:
    """Represents a single environment variable key-value pair"""
    key: str
    value: str
    line_number: int
    is_comment: bool = False
    is_empty: bool = False


@dataclass
class EnvFile:
    """Represents a parsed .env file"""
    path: Path
    keys: Dict[str, EnvKey]
    comments: List[str]
    empty_lines: List[int]
    checksum: str
    
    @property
    def key_count(self) -> int:
        return len(self.keys)
    
    @property
    def has_secrets(self) -> bool:
        """Check if file might contain secrets"""
        secret_patterns = ['password', 'secret', 'key', 'token', 'api']
        return any(
            pattern in key.lower() 
            for key in self.keys.keys() 
            for pattern in secret_patterns
        )


@dataclass
class EnvDiff:
    """Represents the difference between two .env files"""
    only_in_first: Set[str]
    only_in_second: Set[str]
    common_keys: Set[str]
    different_values: Dict[str, Tuple[str, str]]
    
    @property
    def has_differences(self) -> bool:
        return bool(
            self.only_in_first or 
            self.only_in_second or 
            self.different_values
        )


@dataclass
class ValidationResult:
    """Results from validating an .env file"""
    is_valid: bool
    missing_required: Set[str]
    extra_keys: Set[str]
    errors: List[str]
    warnings: List[str]


@dataclass
class SecurityIssue:
    """Represents a security issue found in .env file"""
    severity: str  # HIGH, MEDIUM, LOW
    key: str
    issue: str
    recommendation: str


@dataclass
class SyncResult:
    """Results from syncing two .env files"""
    keys_added: List[str]
    keys_updated: List[str]
    keys_skipped: List[str]
    success: bool
    message: str


# ============== MAIN CLASS ==============

class EnvSync:
    """
    Main class for .env file operations.
    
    Provides functionality for comparing, validating, syncing, and managing
    environment configuration files.
    
    Example:
        >>> sync = EnvSync()
        >>> diff = sync.compare('.env.local', '.env.prod')
        >>> print(f"Found {len(diff.only_in_first)} unique keys in first file")
    """
    
    def __init__(self, verbose: bool = False):
        """
        Initialize EnvSync.
        
        Args:
            verbose: Enable verbose output for debugging
        """
        self.verbose = verbose
        self._cache: Dict[str, EnvFile] = {}
    
    # ========== FILE PARSING ==========
    
    def parse_env_file(self, filepath: str) -> EnvFile:
        """
        Parse a .env file into structured data.
        
        Args:
            filepath: Path to .env file
            
        Returns:
            EnvFile object with parsed data
            
        Raises:
            FileNotFoundError: If file doesn't exist
            ValueError: If file is invalid
        """
        path = Path(filepath).resolve()
        
        # Validate file exists
        if not path.exists():
            raise FileNotFoundError(f"File not found: {filepath}")
        
        if not path.is_file():
            raise ValueError(f"Path is not a file: {filepath}")
        
        # Check cache
        cache_key = str(path)
        if cache_key in self._cache:
            if self.verbose:
                print(f"[CACHE] Using cached data for {path.name}")
            return self._cache[cache_key]
        
        # Parse file
        keys: Dict[str, EnvKey] = {}
        comments: List[str] = []
        empty_lines: List[int] = []
        
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()
            lines = content.splitlines()
        
        for line_num, line in enumerate(lines, start=1):
            stripped = line.strip()
            
            # Empty line
            if not stripped:
                empty_lines.append(line_num)
                continue
            
            # Comment line
            if stripped.startswith('#'):
                comments.append(stripped[1:].strip())
                continue
            
            # Key-value pair
            if '=' in line:
                key, value = self._parse_key_value(line)
                if key:
                    keys[key] = EnvKey(
                        key=key,
                        value=value,
                        line_number=line_num
                    )
        
        # Calculate checksum
        checksum = hashlib.md5(content.encode()).hexdigest()
        
        env_file = EnvFile(
            path=path,
            keys=keys,
            comments=comments,
            empty_lines=empty_lines,
            checksum=checksum
        )
        
        # Cache result
        self._cache[cache_key] = env_file
        
        if self.verbose:
            print(f"[PARSE] {path.name}: {len(keys)} keys, {len(comments)} comments")
        
        return env_file
    
    def _parse_key_value(self, line: str) -> Tuple[str, str]:
        """
        Parse a key=value line from .env file.
        
        Handles:
        - KEY=value
        - KEY="value"
        - KEY='value'
        - KEY=value # comment
        - export KEY=value
        
        Args:
            line: Single line from .env file
            
        Returns:
            Tuple of (key, value)
        """
        # Remove 'export' prefix if present
        line = re.sub(r'^\s*export\s+', '', line)
        
        # Split on first =
        if '=' not in line:
            return ('', '')
        
        key, value = line.split('=', 1)
        key = key.strip()
        value = value.strip()
        
        # Remove inline comments
        # Handle: value # comment
        # But NOT: "value # not a comment"
        if '#' in value and not (value.startswith('"') or value.startswith("'")):
            value = value.split('#')[0].strip()
        
        # Remove quotes
        if value.startswith('"') and value.endswith('"'):
            value = value[1:-1]
        elif value.startswith("'") and value.endswith("'"):
            value = value[1:-1]
        
        return (key, value)
    
    # ========== COMPARISON ==========
    
    def compare(self, file1: str, file2: str) -> EnvDiff:
        """
        Compare two .env files and return differences.
        
        Args:
            file1: Path to first .env file
            file2: Path to second .env file
            
        Returns:
            EnvDiff object containing differences
        """
        env1 = self.parse_env_file(file1)
        env2 = self.parse_env_file(file2)
        
        keys1 = set(env1.keys.keys())
        keys2 = set(env2.keys.keys())
        
        only_in_first = keys1 - keys2
        only_in_second = keys2 - keys1
        common_keys = keys1 & keys2
        
        # Check for different values
        different_values = {}
        for key in common_keys:
            val1 = env1.keys[key].value
            val2 = env2.keys[key].value
            if val1 != val2:
                different_values[key] = (val1, val2)
        
        return EnvDiff(
            only_in_first=only_in_first,
            only_in_second=only_in_second,
            common_keys=common_keys,
            different_values=different_values
        )
    
    def format_diff(self, diff: EnvDiff, file1_name: str, file2_name: str) -> str:
        """
        Format EnvDiff as human-readable string.
        
        Args:
            diff: EnvDiff object to format
            file1_name: Name of first file
            file2_name: Name of second file
            
        Returns:
            Formatted diff string
        """
        lines = []
        lines.append(f"\n{'='*60}")
        lines.append(f"DIFF: {file1_name} <=> {file2_name}")
        lines.append(f"{'='*60}\n")
        
        if not diff.has_differences:
            lines.append("[OK] Files are identical!\n")
            return '\n'.join(lines)
        
        # Keys only in first file
        if diff.only_in_first:
            lines.append(f"[ONLY IN {file1_name}] ({len(diff.only_in_first)} keys):")
            for key in sorted(diff.only_in_first):
                lines.append(f"  - {key}")
            lines.append("")
        
        # Keys only in second file
        if diff.only_in_second:
            lines.append(f"[ONLY IN {file2_name}] ({len(diff.only_in_second)} keys):")
            for key in sorted(diff.only_in_second):
                lines.append(f"  + {key}")
            lines.append("")
        
        # Keys with different values
        if diff.different_values:
            lines.append(f"[DIFFERENT VALUES] ({len(diff.different_values)} keys):")
            for key in sorted(diff.different_values.keys()):
                val1, val2 = diff.different_values[key]
                lines.append(f"  ~ {key}:")
                lines.append(f"    {file1_name}: {val1}")
                lines.append(f"    {file2_name}: {val2}")
            lines.append("")
        
        # Summary
        lines.append(f"{'='*60}")
        lines.append(f"SUMMARY:")
        lines.append(f"  Common keys: {len(diff.common_keys)}")
        lines.append(f"  Only in {file1_name}: {len(diff.only_in_first)}")
        lines.append(f"  Only in {file2_name}: {len(diff.only_in_second)}")
        lines.append(f"  Different values: {len(diff.different_values)}")
        lines.append(f"{'='*60}\n")
        
        return '\n'.join(lines)
    
    # ========== VALIDATION ==========
    
    def validate(self, filepath: str, schema_file: str) -> ValidationResult:
        """
        Validate .env file against a schema.
        
        Schema format (JSON):
        {
            "required": ["KEY1", "KEY2"],
            "optional": ["KEY3"],
            "patterns": {
                "DATABASE_URL": "^postgres://.*"
            }
        }
        
        Args:
            filepath: Path to .env file to validate
            schema_file: Path to schema JSON file
            
        Returns:
            ValidationResult with validation details
        """
        env_file = self.parse_env_file(filepath)
        
        # Load schema
        schema_path = Path(schema_file)
        if not schema_path.exists():
            return ValidationResult(
                is_valid=False,
                missing_required=set(),
                extra_keys=set(),
                errors=[f"Schema file not found: {schema_file}"],
                warnings=[]
            )
        
        with open(schema_path, 'r') as f:
            schema = json.load(f)
        
        required_keys = set(schema.get('required', []))
        optional_keys = set(schema.get('optional', []))
        patterns = schema.get('patterns', {})
        
        actual_keys = set(env_file.keys.keys())
        
        # Check for missing required keys
        missing_required = required_keys - actual_keys
        
        # Check for extra keys (not in required or optional)
        allowed_keys = required_keys | optional_keys
        extra_keys = actual_keys - allowed_keys
        
        # Validate patterns
        errors = []
        warnings = []
        
        for key, pattern in patterns.items():
            if key in env_file.keys:
                value = env_file.keys[key].value
                if not re.match(pattern, value):
                    errors.append(
                        f"Key '{key}' value doesn't match pattern: {pattern}"
                    )
        
        # Check for potential issues
        for key in actual_keys:
            value = env_file.keys[key].value
            
            # Warn about empty values
            if not value:
                warnings.append(f"Key '{key}' has empty value")
            
            # Warn about localhost in production-looking files
            if 'prod' in filepath.lower() and 'localhost' in value.lower():
                warnings.append(f"Key '{key}' contains 'localhost' in production file")
        
        is_valid = (len(missing_required) == 0) and (len(errors) == 0)
        
        return ValidationResult(
            is_valid=is_valid,
            missing_required=missing_required,
            extra_keys=extra_keys,
            errors=errors,
            warnings=warnings
        )
    
    # ========== TEMPLATE GENERATION ==========
    
    def generate_template(self, filepath: str, output_file: Optional[str] = None) -> str:
        """
        Generate .env.template from .env file (strips values).
        
        Args:
            filepath: Path to source .env file
            output_file: Optional path for output template file
            
        Returns:
            Template content as string
        """
        env_file = self.parse_env_file(filepath)
        
        lines = []
        lines.append("# Environment Configuration Template")
        lines.append(f"# Generated from: {env_file.path.name}")
        lines.append(f"# Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("# ")
        lines.append("# Copy this file to .env and fill in the values")
        lines.append("")
        
        # Add keys with empty values
        for key in sorted(env_file.keys.keys()):
            env_key = env_file.keys[key]
            
            # Add hint if value looks like a specific type
            hint = self._get_value_hint(env_key.value)
            if hint:
                lines.append(f"# {hint}")
            
            lines.append(f"{key}=")
            lines.append("")
        
        template_content = '\n'.join(lines)
        
        # Save to file if requested
        if output_file:
            output_path = Path(output_file)
            output_path.write_text(template_content, encoding='utf-8')
            if self.verbose:
                print(f"[TEMPLATE] Written to: {output_file}")
        
        return template_content
    
    def _get_value_hint(self, value: str) -> str:
        """Get a hint about what type of value is expected"""
        if not value:
            return ""
        
        # Check for common patterns
        if value.isdigit():
            return "Example: numeric value"
        elif value.lower() in ('true', 'false'):
            return "Example: true or false"
        elif value.startswith('postgres://'):
            return "Example: postgres://user:pass@host:port/dbname"
        elif value.startswith('http://') or value.startswith('https://'):
            return "Example: https://api.example.com"
        elif '@' in value and '.' in value:
            return "Example: email@example.com"
        
        # For other values, return generic hint (don't expose actual value)
        return "Example: (fill in your value here)"
    
    # ========== SYNC ==========
    
    def sync(
        self, 
        source_file: str, 
        target_file: str, 
        keys: Optional[List[str]] = None,
        dry_run: bool = False,
        overwrite: bool = False
    ) -> SyncResult:
        """
        Sync keys from source .env to target .env.
        
        By default, only adds missing keys (doesn't overwrite existing).
        
        Args:
            source_file: Path to source .env file
            target_file: Path to target .env file
            keys: Optional list of specific keys to sync (None = all)
            dry_run: If True, don't actually write changes
            overwrite: If True, overwrite existing keys with source values
            
        Returns:
            SyncResult with sync details
        """
        source = self.parse_env_file(source_file)
        
        # Check if target exists
        target_path = Path(target_file)
        if target_path.exists():
            target = self.parse_env_file(target_file)
        else:
            # Create empty target
            target = EnvFile(
                path=target_path,
                keys={},
                comments=[],
                empty_lines=[],
                checksum=""
            )
        
        # Determine which keys to sync
        if keys:
            keys_to_sync = set(keys) & set(source.keys.keys())
        else:
            keys_to_sync = set(source.keys.keys())
        
        keys_added = []
        keys_updated = []
        keys_skipped = []
        
        # Build new target content
        new_content = []
        
        # Add existing target keys
        existing_keys = set()
        if target.keys:
            for key, env_key in sorted(target.keys.items(), key=lambda x: x[1].line_number):
                if key in keys_to_sync and key in source.keys and overwrite:
                    # Overwrite with source value
                    new_content.append(f"{key}={source.keys[key].value}")
                    keys_updated.append(key)
                    existing_keys.add(key)
                else:
                    # Keep existing value
                    new_content.append(f"{key}={env_key.value}")
                    existing_keys.add(key)
                    if key in keys_to_sync:
                        keys_skipped.append(key)
        
        # Add missing keys from source
        for key in sorted(keys_to_sync - existing_keys):
            new_content.append(f"{key}={source.keys[key].value}")
            keys_added.append(key)
        
        # Write to file unless dry run
        if not dry_run:
            target_path.write_text('\n'.join(new_content) + '\n', encoding='utf-8')
            # Clear cache for target file so next read gets fresh data
            cache_key = str(target_path)
            if cache_key in self._cache:
                del self._cache[cache_key]
        
        success = True
        message = f"Synced {len(keys_added)} new keys"
        if keys_updated:
            message += f", updated {len(keys_updated)} keys"
        if keys_skipped:
            message += f", skipped {len(keys_skipped)} existing keys"
        
        if dry_run:
            message += " (DRY RUN - no changes made)"
        
        return SyncResult(
            keys_added=keys_added,
            keys_updated=keys_updated,
            keys_skipped=keys_skipped,
            success=success,
            message=message
        )
    
    # ========== SCAN ==========
    
    def scan(self, directory: str, recursive: bool = True) -> List[Path]:
        """
        Scan directory for .env files.
        
        Args:
            directory: Directory to scan
            recursive: If True, scan subdirectories
            
        Returns:
            List of Path objects for found .env files
        """
        dir_path = Path(directory).resolve()
        
        if not dir_path.exists():
            raise FileNotFoundError(f"Directory not found: {directory}")
        
        if not dir_path.is_dir():
            raise ValueError(f"Path is not a directory: {directory}")
        
        env_files = []
        
        # Pattern for .env files
        patterns = [
            '.env',
            '.env.*',  # .env.local, .env.prod, etc.
        ]
        
        if recursive:
            for pattern in patterns:
                env_files.extend(dir_path.rglob(pattern))
        else:
            for pattern in patterns:
                env_files.extend(dir_path.glob(pattern))
        
        # Filter out directories
        env_files = [f for f in env_files if f.is_file()]
        
        # Sort by name
        env_files.sort()
        
        if self.verbose:
            print(f"[SCAN] Found {len(env_files)} .env files in {directory}")
        
        return env_files
    
    # ========== INFO ==========
    
    def info(self, filepath: str) -> Dict[str, any]:
        """
        Get detailed info about an .env file.
        
        Args:
            filepath: Path to .env file
            
        Returns:
            Dictionary with file information
        """
        env_file = self.parse_env_file(filepath)
        
        # Calculate stats
        total_lines = env_file.keys[list(env_file.keys.keys())[-1]].line_number if env_file.keys else 0
        empty_value_count = sum(1 for key in env_file.keys.values() if not key.value)
        
        # Get file size
        file_size = env_file.path.stat().st_size
        
        # Modified time
        modified_time = datetime.fromtimestamp(env_file.path.stat().st_mtime)
        
        return {
            'path': str(env_file.path),
            'name': env_file.path.name,
            'size_bytes': file_size,
            'modified': modified_time.isoformat(),
            'checksum': env_file.checksum,
            'key_count': len(env_file.keys),
            'comment_count': len(env_file.comments),
            'empty_lines': len(env_file.empty_lines),
            'total_lines': total_lines,
            'empty_values': empty_value_count,
            'has_secrets': env_file.has_secrets,
            'keys': list(env_file.keys.keys())
        }
    
    # ========== SECURITY CHECK ==========
    
    def check_security(self, filepath: str) -> List[SecurityIssue]:
        """
        Check .env file for common security issues.
        
        Args:
            filepath: Path to .env file
            
        Returns:
            List of SecurityIssue objects
        """
        env_file = self.parse_env_file(filepath)
        issues = []
        
        # Check 1: Empty values for sensitive keys
        sensitive_patterns = ['password', 'secret', 'key', 'token', 'api']
        for key, env_key in env_file.keys.items():
            if any(pattern in key.lower() for pattern in sensitive_patterns):
                if not env_key.value:
                    issues.append(SecurityIssue(
                        severity='HIGH',
                        key=key,
                        issue='Sensitive key has empty value',
                        recommendation='Ensure sensitive keys have values before deployment'
                    ))
        
        # Check 2: Weak passwords (if they look like passwords)
        for key, env_key in env_file.keys.items():
            if 'password' in key.lower() and env_key.value:
                if len(env_key.value) < 12:
                    issues.append(SecurityIssue(
                        severity='MEDIUM',
                        key=key,
                        issue=f'Password appears weak (only {len(env_key.value)} characters)',
                        recommendation='Use passwords with at least 12 characters'
                    ))
        
        # Check 3: Hardcoded localhost URLs in production-looking files
        if 'prod' in str(env_file.path).lower():
            for key, env_key in env_file.keys.items():
                if 'localhost' in env_key.value.lower() or '127.0.0.1' in env_key.value:
                    issues.append(SecurityIssue(
                        severity='HIGH',
                        key=key,
                        issue='Localhost URL found in production file',
                        recommendation='Replace with production URL'
                    ))
        
        # Check 4: Default/example values
        default_patterns = ['example', 'changeme', 'your_', 'insert_', 'todo']
        for key, env_key in env_file.keys.items():
            if any(pattern in env_key.value.lower() for pattern in default_patterns):
                issues.append(SecurityIssue(
                    severity='MEDIUM',
                    key=key,
                    issue='Value appears to be a placeholder',
                    recommendation='Replace placeholder with actual value'
                ))
        
        # Check 5: Git-tracked .env (check if .gitignore excludes it)
        if env_file.path.name == '.env':
            gitignore_path = env_file.path.parent / '.gitignore'
            if gitignore_path.exists():
                gitignore_content = gitignore_path.read_text()
                if '.env' not in gitignore_content:
                    issues.append(SecurityIssue(
                        severity='HIGH',
                        key='<file>',
                        issue='.env file may not be in .gitignore',
                        recommendation='Add .env to .gitignore to prevent committing secrets'
                    ))
        
        return issues


# ============== CLI INTERFACE ==============

def main():
    """CLI entry point for EnvSync"""
    parser = argparse.ArgumentParser(
        description='EnvSync - Environment File Management Tool',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  envsync compare .env.local .env.prod      # Compare two env files
  envsync validate .env .env.schema         # Validate against schema
  envsync template .env -o .env.template    # Generate template
  envsync sync .env.local .env.prod         # Sync missing keys
  envsync scan ./project                    # Find all .env files
  envsync info .env                         # Show file info
  envsync check .env                        # Security check

For more information: https://github.com/DonkRonk17/EnvSync
        """
    )
    
    parser.add_argument('--version', action='version', version=f'EnvSync {VERSION}')
    parser.add_argument('-v', '--verbose', action='store_true', help='Enable verbose output')
    
    subparsers = parser.add_subparsers(dest='command', help='Command to execute')
    
    # Compare command
    compare_parser = subparsers.add_parser('compare', help='Compare two .env files')
    compare_parser.add_argument('file1', help='First .env file')
    compare_parser.add_argument('file2', help='Second .env file')
    
    # Validate command
    validate_parser = subparsers.add_parser('validate', help='Validate .env against schema')
    validate_parser.add_argument('file', help='.env file to validate')
    validate_parser.add_argument('schema', help='JSON schema file')
    
    # Template command
    template_parser = subparsers.add_parser('template', help='Generate .env.template')
    template_parser.add_argument('file', help='Source .env file')
    template_parser.add_argument('-o', '--output', help='Output file (default: stdout)')
    
    # Sync command
    sync_parser = subparsers.add_parser('sync', help='Sync keys between .env files')
    sync_parser.add_argument('source', help='Source .env file')
    sync_parser.add_argument('target', help='Target .env file')
    sync_parser.add_argument('-k', '--keys', nargs='+', help='Specific keys to sync')
    sync_parser.add_argument('--dry-run', action='store_true', help='Show what would be done')
    sync_parser.add_argument('--overwrite', action='store_true', help='Overwrite existing keys')
    
    # Scan command
    scan_parser = subparsers.add_parser('scan', help='Scan directory for .env files')
    scan_parser.add_argument('directory', help='Directory to scan')
    scan_parser.add_argument('--no-recursive', action='store_true', help='Don\'t scan subdirectories')
    
    # Info command
    info_parser = subparsers.add_parser('info', help='Show .env file info')
    info_parser.add_argument('file', help='.env file')
    
    # Check command
    check_parser = subparsers.add_parser('check', help='Security check for .env file')
    check_parser.add_argument('file', help='.env file')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return 1
    
    # Initialize EnvSync
    envsync = EnvSync(verbose=args.verbose)
    
    try:
        # Execute command
        if args.command == 'compare':
            diff = envsync.compare(args.file1, args.file2)
            output = envsync.format_diff(diff, args.file1, args.file2)
            print(output)
            return 0 if not diff.has_differences else 1
        
        elif args.command == 'validate':
            result = envsync.validate(args.file, args.schema)
            
            print(f"\n{'='*60}")
            print(f"VALIDATION: {args.file}")
            print(f"{'='*60}\n")
            
            if result.is_valid:
                print("[OK] Validation passed!\n")
            else:
                print("[FAIL] Validation failed!\n")
            
            if result.missing_required:
                print(f"[MISSING REQUIRED] ({len(result.missing_required)} keys):")
                for key in sorted(result.missing_required):
                    print(f"  - {key}")
                print("")
            
            if result.extra_keys:
                print(f"[EXTRA KEYS] ({len(result.extra_keys)} keys):")
                for key in sorted(result.extra_keys):
                    print(f"  + {key}")
                print("")
            
            if result.errors:
                print(f"[ERRORS] ({len(result.errors)}):")
                for error in result.errors:
                    print(f"  [X] {error}")
                print("")
            
            if result.warnings:
                print(f"[WARNINGS] ({len(result.warnings)}):")
                for warning in result.warnings:
                    print(f"  [!] {warning}")
                print("")
            
            return 0 if result.is_valid else 1
        
        elif args.command == 'template':
            template = envsync.generate_template(args.file, args.output)
            if not args.output:
                print(template)
            else:
                print(f"[OK] Template written to: {args.output}")
            return 0
        
        elif args.command == 'sync':
            result = envsync.sync(
                args.source, 
                args.target, 
                keys=args.keys,
                dry_run=args.dry_run,
                overwrite=args.overwrite
            )
            
            print(f"\n{'='*60}")
            print(f"SYNC: {args.source} -> {args.target}")
            print(f"{'='*60}\n")
            
            print(f"[OK] {result.message}\n")
            
            if result.keys_added:
                print(f"[ADDED] ({len(result.keys_added)} keys):")
                for key in result.keys_added:
                    print(f"  + {key}")
                print("")
            
            if result.keys_updated:
                print(f"[UPDATED] ({len(result.keys_updated)} keys):")
                for key in result.keys_updated:
                    print(f"  ~ {key}")
                print("")
            
            if result.keys_skipped:
                print(f"[SKIPPED] ({len(result.keys_skipped)} keys - already exist):")
                for key in result.keys_skipped:
                    print(f"  = {key}")
                print("")
            
            return 0
        
        elif args.command == 'scan':
            files = envsync.scan(args.directory, recursive=not args.no_recursive)
            
            print(f"\n{'='*60}")
            print(f"SCAN: {args.directory}")
            print(f"{'='*60}\n")
            
            if not files:
                print("[NONE] No .env files found\n")
                return 1
            
            print(f"[FOUND] {len(files)} .env files:\n")
            for filepath in files:
                rel_path = filepath.relative_to(Path(args.directory))
                print(f"  {rel_path}")
            print("")
            
            return 0
        
        elif args.command == 'info':
            info = envsync.info(args.file)
            
            print(f"\n{'='*60}")
            print(f"INFO: {info['name']}")
            print(f"{'='*60}\n")
            
            print(f"Path:         {info['path']}")
            print(f"Size:         {info['size_bytes']} bytes")
            print(f"Modified:     {info['modified']}")
            print(f"Checksum:     {info['checksum']}")
            print(f"Key count:    {info['key_count']}")
            print(f"Comments:     {info['comment_count']}")
            print(f"Empty lines:  {info['empty_lines']}")
            print(f"Total lines:  {info['total_lines']}")
            print(f"Empty values: {info['empty_values']}")
            print(f"Has secrets:  {'Yes' if info['has_secrets'] else 'No'}")
            print(f"\nKeys:")
            for key in info['keys']:
                print(f"  - {key}")
            print("")
            
            return 0
        
        elif args.command == 'check':
            issues = envsync.check_security(args.file)
            
            print(f"\n{'='*60}")
            print(f"SECURITY CHECK: {args.file}")
            print(f"{'='*60}\n")
            
            if not issues:
                print("[OK] No security issues found!\n")
                return 0
            
            print(f"[ISSUES] Found {len(issues)} potential security issues:\n")
            
            # Group by severity
            high = [i for i in issues if i.severity == 'HIGH']
            medium = [i for i in issues if i.severity == 'MEDIUM']
            low = [i for i in issues if i.severity == 'LOW']
            
            for severity, items in [('HIGH', high), ('MEDIUM', medium), ('LOW', low)]:
                if items:
                    print(f"[{severity}] ({len(items)} issues):")
                    for issue in items:
                        print(f"  Key: {issue.key}")
                        print(f"  Issue: {issue.issue}")
                        print(f"  Recommendation: {issue.recommendation}")
                        print("")
            
            return 1
        
        else:
            parser.print_help()
            return 1
    
    except FileNotFoundError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1
    except ValueError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"[ERROR] Unexpected error: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
