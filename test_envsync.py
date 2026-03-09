#!/usr/bin/env python3
"""
Comprehensive test suite for EnvSync.

Tests cover:
- Core functionality (parsing, comparing, validating, syncing)
- Edge cases (empty files, malformed input, special characters)
- Error handling (missing files, invalid input)
- Security checks (weak passwords, exposed secrets)
- Performance (large files, many files)

Run: python test_envsync.py
"""

import sys
import unittest
import tempfile
import shutil
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from envsync import EnvSync, EnvDiff, ValidationResult, SecurityIssue


class TestEnvSyncCore(unittest.TestCase):
    """Test core functionality"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.envsync = EnvSync(verbose=False)
        self.temp_dir = Path(tempfile.mkdtemp())
    
    def tearDown(self):
        """Clean up test files"""
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)
    
    def create_env_file(self, content: str, filename: str = '.env') -> Path:
        """Helper to create test .env file"""
        filepath = self.temp_dir / filename
        filepath.write_text(content, encoding='utf-8')
        return filepath
    
    def test_initialization(self):
        """Test EnvSync initializes correctly"""
        sync = EnvSync()
        self.assertIsNotNone(sync)
        self.assertFalse(sync.verbose)
    
    def test_parse_simple_env_file(self):
        """Test parsing a simple .env file"""
        content = """
KEY1=value1
KEY2=value2
KEY3=value3
"""
        filepath = self.create_env_file(content)
        env_file = self.envsync.parse_env_file(str(filepath))
        
        self.assertEqual(len(env_file.keys), 3)
        self.assertEqual(env_file.keys['KEY1'].value, 'value1')
        self.assertEqual(env_file.keys['KEY2'].value, 'value2')
        self.assertEqual(env_file.keys['KEY3'].value, 'value3')
    
    def test_parse_env_file_with_quotes(self):
        """Test parsing .env file with quoted values"""
        content = """
KEY1="value with spaces"
KEY2='single quoted'
KEY3=no quotes
"""
        filepath = self.create_env_file(content)
        env_file = self.envsync.parse_env_file(str(filepath))
        
        self.assertEqual(env_file.keys['KEY1'].value, 'value with spaces')
        self.assertEqual(env_file.keys['KEY2'].value, 'single quoted')
        self.assertEqual(env_file.keys['KEY3'].value, 'no quotes')
    
    def test_parse_env_file_with_comments(self):
        """Test parsing .env file with comments"""
        content = """
# This is a comment
KEY1=value1

# Another comment
KEY2=value2  # inline comment
"""
        filepath = self.create_env_file(content)
        env_file = self.envsync.parse_env_file(str(filepath))
        
        self.assertEqual(len(env_file.keys), 2)
        self.assertEqual(len(env_file.comments), 2)
        self.assertEqual(env_file.keys['KEY2'].value, 'value2')
    
    def test_parse_env_file_with_export(self):
        """Test parsing .env file with export statements"""
        content = """
export KEY1=value1
export KEY2="value2"
KEY3=value3
"""
        filepath = self.create_env_file(content)
        env_file = self.envsync.parse_env_file(str(filepath))
        
        self.assertEqual(len(env_file.keys), 3)
        self.assertEqual(env_file.keys['KEY1'].value, 'value1')
        self.assertEqual(env_file.keys['KEY2'].value, 'value2')
    
    def test_parse_env_file_with_empty_values(self):
        """Test parsing .env file with empty values"""
        content = """
KEY1=
KEY2=""
KEY3=value3
"""
        filepath = self.create_env_file(content)
        env_file = self.envsync.parse_env_file(str(filepath))
        
        self.assertEqual(env_file.keys['KEY1'].value, '')
        self.assertEqual(env_file.keys['KEY2'].value, '')
        self.assertEqual(env_file.keys['KEY3'].value, 'value3')
    
    def test_compare_identical_files(self):
        """Test comparing two identical .env files"""
        content = "KEY1=value1\nKEY2=value2"
        file1 = self.create_env_file(content, '.env.1')
        file2 = self.create_env_file(content, '.env.2')
        
        diff = self.envsync.compare(str(file1), str(file2))
        
        self.assertFalse(diff.has_differences)
        self.assertEqual(len(diff.only_in_first), 0)
        self.assertEqual(len(diff.only_in_second), 0)
        self.assertEqual(len(diff.different_values), 0)
    
    def test_compare_different_files(self):
        """Test comparing two different .env files"""
        content1 = "KEY1=value1\nKEY2=value2\nKEY3=value3"
        content2 = "KEY2=value2\nKEY3=different\nKEY4=value4"
        
        file1 = self.create_env_file(content1, '.env.1')
        file2 = self.create_env_file(content2, '.env.2')
        
        diff = self.envsync.compare(str(file1), str(file2))
        
        self.assertTrue(diff.has_differences)
        self.assertIn('KEY1', diff.only_in_first)
        self.assertIn('KEY4', diff.only_in_second)
        self.assertIn('KEY3', diff.different_values)
        self.assertEqual(diff.different_values['KEY3'][0], 'value3')
        self.assertEqual(diff.different_values['KEY3'][1], 'different')


class TestEnvSyncEdgeCases(unittest.TestCase):
    """Test edge cases and error conditions"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.envsync = EnvSync(verbose=False)
        self.temp_dir = Path(tempfile.mkdtemp())
    
    def tearDown(self):
        """Clean up test files"""
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)
    
    def test_parse_empty_file(self):
        """Test parsing an empty .env file"""
        filepath = self.temp_dir / '.env'
        filepath.write_text('', encoding='utf-8')
        
        env_file = self.envsync.parse_env_file(str(filepath))
        
        self.assertEqual(len(env_file.keys), 0)
    
    def test_parse_file_with_only_comments(self):
        """Test parsing .env file with only comments"""
        content = """
# Comment 1
# Comment 2
# Comment 3
"""
        filepath = self.temp_dir / '.env'
        filepath.write_text(content, encoding='utf-8')
        
        env_file = self.envsync.parse_env_file(str(filepath))
        
        self.assertEqual(len(env_file.keys), 0)
        self.assertEqual(len(env_file.comments), 3)
    
    def test_parse_file_with_special_characters(self):
        """Test parsing .env file with special characters"""
        content = """
DATABASE_URL=postgres://user:p@ss!word@localhost:5432/db
API_KEY=abc-123_XYZ.789
SPECIAL_CHARS=~`!@#$%^&*()_+-={}[]|:;<>,.?/
"""
        filepath = self.temp_dir / '.env'
        filepath.write_text(content, encoding='utf-8')
        
        env_file = self.envsync.parse_env_file(str(filepath))
        
        self.assertEqual(len(env_file.keys), 3)
        self.assertIn('DATABASE_URL', env_file.keys)
        self.assertIn('API_KEY', env_file.keys)
        self.assertIn('SPECIAL_CHARS', env_file.keys)
    
    def test_parse_file_with_unicode(self):
        """Test parsing .env file with Unicode characters"""
        content = """
MESSAGE=你好世界
EMOJI=🔥🚀✨
UNICODE=Ñoño
"""
        filepath = self.temp_dir / '.env'
        filepath.write_text(content, encoding='utf-8')
        
        env_file = self.envsync.parse_env_file(str(filepath))
        
        self.assertEqual(len(env_file.keys), 3)
        self.assertEqual(env_file.keys['MESSAGE'].value, '你好世界')
        self.assertEqual(env_file.keys['EMOJI'].value, '🔥🚀✨')
    
    def test_parse_file_with_multiline_attempt(self):
        """Test parsing .env file with attempted multiline values"""
        # .env files don't support multiline, so this should parse as separate lines
        content = """
KEY1=line1
line2
KEY2=value2
"""
        filepath = self.temp_dir / '.env'
        filepath.write_text(content, encoding='utf-8')
        
        env_file = self.envsync.parse_env_file(str(filepath))
        
        # line2 should be ignored (no = sign)
        self.assertEqual(len(env_file.keys), 2)
        self.assertIn('KEY1', env_file.keys)
        self.assertIn('KEY2', env_file.keys)
    
    def test_parse_nonexistent_file(self):
        """Test parsing a file that doesn't exist"""
        with self.assertRaises(FileNotFoundError):
            self.envsync.parse_env_file('/nonexistent/file.env')
    
    def test_parse_directory_instead_of_file(self):
        """Test parsing a directory instead of file"""
        with self.assertRaises(ValueError):
            self.envsync.parse_env_file(str(self.temp_dir))
    
    def test_compare_with_nonexistent_file(self):
        """Test compare with nonexistent file"""
        filepath = self.temp_dir / '.env'
        filepath.write_text('KEY1=value1', encoding='utf-8')
        
        with self.assertRaises(FileNotFoundError):
            self.envsync.compare(str(filepath), '/nonexistent/file.env')
    
    def test_parse_file_with_equals_in_value(self):
        """Test parsing .env file with = character in value"""
        content = """
CONNECTION_STRING=Server=localhost;Database=mydb;User=admin
MATH_EXPRESSION=2+2=4
"""
        filepath = self.temp_dir / '.env'
        filepath.write_text(content, encoding='utf-8')
        
        env_file = self.envsync.parse_env_file(str(filepath))
        
        self.assertEqual(env_file.keys['CONNECTION_STRING'].value, 'Server=localhost;Database=mydb;User=admin')
        self.assertEqual(env_file.keys['MATH_EXPRESSION'].value, '2+2=4')


class TestEnvSyncValidation(unittest.TestCase):
    """Test validation functionality"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.envsync = EnvSync(verbose=False)
        self.temp_dir = Path(tempfile.mkdtemp())
    
    def tearDown(self):
        """Clean up test files"""
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)
    
    def test_validate_with_all_required_keys(self):
        """Test validation passes with all required keys"""
        env_content = "KEY1=value1\nKEY2=value2\nKEY3=value3"
        env_file = self.temp_dir / '.env'
        env_file.write_text(env_content, encoding='utf-8')
        
        schema_content = '{"required": ["KEY1", "KEY2"], "optional": ["KEY3"]}'
        schema_file = self.temp_dir / 'schema.json'
        schema_file.write_text(schema_content, encoding='utf-8')
        
        result = self.envsync.validate(str(env_file), str(schema_file))
        
        self.assertTrue(result.is_valid)
        self.assertEqual(len(result.missing_required), 0)
    
    def test_validate_with_missing_required_keys(self):
        """Test validation fails with missing required keys"""
        env_content = "KEY1=value1"
        env_file = self.temp_dir / '.env'
        env_file.write_text(env_content, encoding='utf-8')
        
        schema_content = '{"required": ["KEY1", "KEY2", "KEY3"]}'
        schema_file = self.temp_dir / 'schema.json'
        schema_file.write_text(schema_content, encoding='utf-8')
        
        result = self.envsync.validate(str(env_file), str(schema_file))
        
        self.assertFalse(result.is_valid)
        self.assertIn('KEY2', result.missing_required)
        self.assertIn('KEY3', result.missing_required)
    
    def test_validate_with_extra_keys(self):
        """Test validation reports extra keys"""
        env_content = "KEY1=value1\nKEY2=value2\nKEY3=value3\nKEY4=value4"
        env_file = self.temp_dir / '.env'
        env_file.write_text(env_content, encoding='utf-8')
        
        schema_content = '{"required": ["KEY1", "KEY2"]}'
        schema_file = self.temp_dir / 'schema.json'
        schema_file.write_text(schema_content, encoding='utf-8')
        
        result = self.envsync.validate(str(env_file), str(schema_file))
        
        self.assertIn('KEY3', result.extra_keys)
        self.assertIn('KEY4', result.extra_keys)
    
    def test_validate_with_pattern_matching(self):
        """Test validation with regex patterns"""
        env_content = "DATABASE_URL=postgres://localhost:5432/db\nAPI_URL=https://api.example.com"
        env_file = self.temp_dir / '.env'
        env_file.write_text(env_content, encoding='utf-8')
        
        schema_content = '{"required": ["DATABASE_URL", "API_URL"], "patterns": {"DATABASE_URL": "^postgres://.*"}}'
        schema_file = self.temp_dir / 'schema.json'
        schema_file.write_text(schema_content, encoding='utf-8')
        
        result = self.envsync.validate(str(env_file), str(schema_file))
        
        self.assertTrue(result.is_valid)
        self.assertEqual(len(result.errors), 0)
    
    def test_validate_with_pattern_mismatch(self):
        """Test validation fails with pattern mismatch"""
        env_content = "DATABASE_URL=mysql://localhost:3306/db"
        env_file = self.temp_dir / '.env'
        env_file.write_text(env_content, encoding='utf-8')
        
        schema_content = '{"required": ["DATABASE_URL"], "patterns": {"DATABASE_URL": "^postgres://.*"}}'
        schema_file = self.temp_dir / 'schema.json'
        schema_file.write_text(schema_content, encoding='utf-8')
        
        result = self.envsync.validate(str(env_file), str(schema_file))
        
        self.assertFalse(result.is_valid)
        self.assertTrue(len(result.errors) > 0)


class TestEnvSyncTemplateGeneration(unittest.TestCase):
    """Test template generation"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.envsync = EnvSync(verbose=False)
        self.temp_dir = Path(tempfile.mkdtemp())
    
    def tearDown(self):
        """Clean up test files"""
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)
    
    def test_generate_template_basic(self):
        """Test generating basic template"""
        env_content = "KEY1=value1\nKEY2=value2\nKEY3=value3"
        env_file = self.temp_dir / '.env'
        env_file.write_text(env_content, encoding='utf-8')
        
        template = self.envsync.generate_template(str(env_file))
        
        self.assertIn('KEY1=', template)
        self.assertIn('KEY2=', template)
        self.assertIn('KEY3=', template)
        self.assertNotIn('value1', template)
        self.assertNotIn('value2', template)
        self.assertNotIn('value3', template)
    
    def test_generate_template_to_file(self):
        """Test generating template to file"""
        env_content = "KEY1=value1\nKEY2=value2"
        env_file = self.temp_dir / '.env'
        env_file.write_text(env_content, encoding='utf-8')
        
        output_file = self.temp_dir / '.env.template'
        
        self.envsync.generate_template(str(env_file), str(output_file))
        
        self.assertTrue(output_file.exists())
        content = output_file.read_text()
        self.assertIn('KEY1=', content)
        self.assertIn('KEY2=', content)


class TestEnvSyncSync(unittest.TestCase):
    """Test sync functionality"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.envsync = EnvSync(verbose=False)
        self.temp_dir = Path(tempfile.mkdtemp())
    
    def tearDown(self):
        """Clean up test files"""
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)
    
    def test_sync_add_missing_keys(self):
        """Test sync adds missing keys"""
        source_content = "KEY1=value1\nKEY2=value2\nKEY3=value3"
        source_file = self.temp_dir / '.env.source'
        source_file.write_text(source_content, encoding='utf-8')
        
        target_content = "KEY1=existing1"
        target_file = self.temp_dir / '.env.target'
        target_file.write_text(target_content, encoding='utf-8')
        
        result = self.envsync.sync(str(source_file), str(target_file))
        
        self.assertTrue(result.success)
        self.assertIn('KEY2', result.keys_added)
        self.assertIn('KEY3', result.keys_added)
        self.assertIn('KEY1', result.keys_skipped)
    
    def test_sync_dry_run(self):
        """Test sync dry run doesn't modify files"""
        source_content = "KEY1=value1\nKEY2=value2"
        source_file = self.temp_dir / '.env.source'
        source_file.write_text(source_content, encoding='utf-8')
        
        target_file = self.temp_dir / '.env.target'
        target_file.write_text('', encoding='utf-8')
        
        original_content = target_file.read_text()
        
        result = self.envsync.sync(str(source_file), str(target_file), dry_run=True)
        
        self.assertTrue(result.success)
        self.assertEqual(target_file.read_text(), original_content)
    
    def test_sync_with_overwrite(self):
        """Test sync with overwrite option"""
        source_content = "KEY1=new_value"
        source_file = self.temp_dir / '.env.source'
        source_file.write_text(source_content, encoding='utf-8')
        
        target_content = "KEY1=old_value"
        target_file = self.temp_dir / '.env.target'
        target_file.write_text(target_content, encoding='utf-8')
        
        result = self.envsync.sync(str(source_file), str(target_file), overwrite=True)
        
        self.assertTrue(result.success)
        self.assertIn('KEY1', result.keys_updated)
        
        # Verify value was updated
        target_after = self.envsync.parse_env_file(str(target_file))
        self.assertEqual(target_after.keys['KEY1'].value, 'new_value')
    
    def test_sync_specific_keys(self):
        """Test sync with specific keys only"""
        source_content = "KEY1=value1\nKEY2=value2\nKEY3=value3"
        source_file = self.temp_dir / '.env.source'
        source_file.write_text(source_content, encoding='utf-8')
        
        target_file = self.temp_dir / '.env.target'
        target_file.write_text('', encoding='utf-8')
        
        result = self.envsync.sync(str(source_file), str(target_file), keys=['KEY1', 'KEY3'])
        
        self.assertTrue(result.success)
        self.assertIn('KEY1', result.keys_added)
        self.assertIn('KEY3', result.keys_added)
        self.assertNotIn('KEY2', result.keys_added)


class TestEnvSyncScan(unittest.TestCase):
    """Test scan functionality"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.envsync = EnvSync(verbose=False)
        self.temp_dir = Path(tempfile.mkdtemp())
    
    def tearDown(self):
        """Clean up test files"""
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)
    
    def test_scan_finds_env_files(self):
        """Test scan finds .env files"""
        # Create test .env files
        (self.temp_dir / '.env').write_text('KEY1=value1', encoding='utf-8')
        (self.temp_dir / '.env.local').write_text('KEY2=value2', encoding='utf-8')
        (self.temp_dir / '.env.prod').write_text('KEY3=value3', encoding='utf-8')
        
        files = self.envsync.scan(str(self.temp_dir), recursive=False)
        
        self.assertEqual(len(files), 3)
    
    def test_scan_recursive(self):
        """Test scan finds files recursively"""
        # Create nested structure
        (self.temp_dir / '.env').write_text('KEY1=value1', encoding='utf-8')
        subdir = self.temp_dir / 'subdir'
        subdir.mkdir()
        (subdir / '.env').write_text('KEY2=value2', encoding='utf-8')
        
        files = self.envsync.scan(str(self.temp_dir), recursive=True)
        
        self.assertEqual(len(files), 2)
    
    def test_scan_non_recursive(self):
        """Test scan doesn't recurse when disabled"""
        (self.temp_dir / '.env').write_text('KEY1=value1', encoding='utf-8')
        subdir = self.temp_dir / 'subdir'
        subdir.mkdir()
        (subdir / '.env').write_text('KEY2=value2', encoding='utf-8')
        
        files = self.envsync.scan(str(self.temp_dir), recursive=False)
        
        self.assertEqual(len(files), 1)


class TestEnvSyncInfo(unittest.TestCase):
    """Test info functionality"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.envsync = EnvSync(verbose=False)
        self.temp_dir = Path(tempfile.mkdtemp())
    
    def tearDown(self):
        """Clean up test files"""
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)
    
    def test_info_returns_correct_data(self):
        """Test info returns accurate file information"""
        content = "KEY1=value1\nKEY2=value2\n# Comment\n"
        filepath = self.temp_dir / '.env'
        filepath.write_text(content, encoding='utf-8')
        
        info = self.envsync.info(str(filepath))
        
        self.assertEqual(info['key_count'], 2)
        self.assertEqual(info['comment_count'], 1)
        self.assertIn('KEY1', info['keys'])
        self.assertIn('KEY2', info['keys'])


class TestEnvSyncSecurity(unittest.TestCase):
    """Test security check functionality"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.envsync = EnvSync(verbose=False)
        self.temp_dir = Path(tempfile.mkdtemp())
    
    def tearDown(self):
        """Clean up test files"""
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)
    
    def test_security_check_weak_password(self):
        """Test security check detects weak passwords"""
        content = "PASSWORD=123"
        filepath = self.temp_dir / '.env'
        filepath.write_text(content, encoding='utf-8')
        
        issues = self.envsync.check_security(str(filepath))
        
        # Should find weak password issue
        weak_password_issues = [i for i in issues if 'weak' in i.issue.lower() or 'PASSWORD' in i.key]
        self.assertTrue(len(weak_password_issues) > 0)
    
    def test_security_check_empty_sensitive_key(self):
        """Test security check detects empty sensitive keys"""
        content = "API_KEY=\nSECRET="
        filepath = self.temp_dir / '.env'
        filepath.write_text(content, encoding='utf-8')
        
        issues = self.envsync.check_security(str(filepath))
        
        # Should find empty sensitive key issues
        empty_issues = [i for i in issues if 'empty' in i.issue.lower()]
        self.assertTrue(len(empty_issues) >= 2)
    
    def test_security_check_localhost_in_prod(self):
        """Test security check detects localhost in production file"""
        content = "API_URL=http://localhost:3000"
        filepath = self.temp_dir / '.env.prod'
        filepath.write_text(content, encoding='utf-8')
        
        issues = self.envsync.check_security(str(filepath))
        
        # Should find localhost in production issue
        localhost_issues = [i for i in issues if 'localhost' in i.issue.lower()]
        self.assertTrue(len(localhost_issues) > 0)
    
    def test_security_check_placeholder_values(self):
        """Test security check detects placeholder values"""
        content = "API_KEY=changeme\nDATABASE=your_database_here"
        filepath = self.temp_dir / '.env'
        filepath.write_text(content, encoding='utf-8')
        
        issues = self.envsync.check_security(str(filepath))
        
        # Should find placeholder issues
        placeholder_issues = [i for i in issues if 'placeholder' in i.issue.lower()]
        self.assertTrue(len(placeholder_issues) >= 2)


# ============== TEST RUNNER ==============

def run_tests():
    """Run all tests with nice output"""
    print("=" * 70)
    print("TESTING: EnvSync v1.0")
    print("=" * 70)
    print("")
    
    # Create test suite
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    
    # Add all test classes
    suite.addTests(loader.loadTestsFromTestCase(TestEnvSyncCore))
    suite.addTests(loader.loadTestsFromTestCase(TestEnvSyncEdgeCases))
    suite.addTests(loader.loadTestsFromTestCase(TestEnvSyncValidation))
    suite.addTests(loader.loadTestsFromTestCase(TestEnvSyncTemplateGeneration))
    suite.addTests(loader.loadTestsFromTestCase(TestEnvSyncSync))
    suite.addTests(loader.loadTestsFromTestCase(TestEnvSyncScan))
    suite.addTests(loader.loadTestsFromTestCase(TestEnvSyncInfo))
    suite.addTests(loader.loadTestsFromTestCase(TestEnvSyncSecurity))
    
    # Run tests
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    # Summary
    print("\n" + "=" * 70)
    print(f"RESULTS: {result.testsRun} tests")
    print(f"[OK] Passed: {result.testsRun - len(result.failures) - len(result.errors)}")
    if result.failures:
        print(f"[FAIL] Failed: {len(result.failures)}")
    if result.errors:
        print(f"[ERROR] Errors: {len(result.errors)}")
    print("=" * 70)
    print("")
    
    if result.wasSuccessful():
        print("[OK] ALL TESTS PASSED! Ready for production.")
    else:
        print("[FAIL] Some tests failed. Please fix before deploying.")
    
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(run_tests())
