import requests
import sys
import json
from datetime import datetime
import uuid

class BlogPlatformTester:
    def __init__(self, base_url="https://inkspace-2.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.token = None
        self.user_id = None
        self.test_blog_id = None
        self.test_comment_id = None
        self.tests_run = 0
        self.tests_passed = 0
        self.test_results = []

    def log_test(self, name, success, details=""):
        """Log test result"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            print(f"✅ {name} - PASSED")
        else:
            print(f"❌ {name} - FAILED: {details}")
        
        self.test_results.append({
            "test": name,
            "success": success,
            "details": details
        })

    def run_test(self, name, method, endpoint, expected_status, data=None, headers=None):
        """Run a single API test"""
        url = f"{self.api_url}/{endpoint}"
        if headers is None:
            headers = {'Content-Type': 'application/json'}
        if self.token:
            headers['Authorization'] = f'Bearer {self.token}'

        print(f"\n🔍 Testing {name}...")
        print(f"   URL: {url}")
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=headers)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=headers)
            elif method == 'PUT':
                response = requests.put(url, json=data, headers=headers)
            elif method == 'DELETE':
                response = requests.delete(url, headers=headers)

            print(f"   Status: {response.status_code}")
            
            success = response.status_code == expected_status
            details = ""
            
            if not success:
                details = f"Expected {expected_status}, got {response.status_code}"
                try:
                    error_data = response.json()
                    details += f" - {error_data}"
                except:
                    details += f" - {response.text[:200]}"
            
            self.log_test(name, success, details)
            
            if success:
                try:
                    return response.json()
                except:
                    return {}
            else:
                return None

        except Exception as e:
            self.log_test(name, False, f"Exception: {str(e)}")
            return None

    def test_user_registration(self):
        """Test user registration"""
        test_username = f"testuser_{datetime.now().strftime('%H%M%S')}"
        test_email = f"test_{datetime.now().strftime('%H%M%S')}@example.com"
        
        data = {
            "username": test_username,
            "email": test_email,
            "password": "TestPass123!"
        }
        
        response = self.run_test(
            "User Registration",
            "POST",
            "auth/register",
            200,
            data=data
        )
        
        if response and 'access_token' in response:
            self.token = response['access_token']
            print(f"   Token received: {self.token[:20]}...")
            return True
        return False

    def test_user_login(self):
        """Test user login with existing credentials"""
        # First register a user
        test_username = f"loginuser_{datetime.now().strftime('%H%M%S')}"
        test_email = f"login_{datetime.now().strftime('%H%M%S')}@example.com"
        test_password = "LoginPass123!"
        
        # Register
        register_data = {
            "username": test_username,
            "email": test_email,
            "password": test_password
        }
        
        register_response = self.run_test(
            "User Registration for Login Test",
            "POST",
            "auth/register",
            200,
            data=register_data
        )
        
        if not register_response:
            return False
        
        # Now test login
        login_data = {
            "email": test_email,
            "password": test_password
        }
        
        response = self.run_test(
            "User Login",
            "POST",
            "auth/login",
            200,
            data=login_data
        )
        
        if response and 'access_token' in response:
            # Keep the original token for other tests
            print(f"   Login token received: {response['access_token'][:20]}...")
            return True
        return False

    def test_get_current_user(self):
        """Test getting current user profile"""
        response = self.run_test(
            "Get Current User Profile",
            "GET",
            "users/me",
            200
        )
        
        if response and 'id' in response:
            self.user_id = response['id']
            print(f"   User ID: {self.user_id}")
            return True
        return False

    def test_update_user_profile(self):
        """Test updating user profile"""
        data = {
            "bio": "This is my test bio for the blog platform!"
        }
        
        response = self.run_test(
            "Update User Profile",
            "PUT",
            "users/me",
            200,
            data=data
        )
        
        return response is not None

    def test_create_blog(self):
        """Test creating a new blog"""
        data = {
            "title": "My Test Blog Post",
            "content": "# Welcome to my blog\n\nThis is a **test blog post** with *markdown* content.\n\n- Item 1\n- Item 2\n- Item 3\n\n```python\nprint('Hello World')\n```"
        }
        
        response = self.run_test(
            "Create Blog",
            "POST",
            "blogs",
            200,
            data=data
        )
        
        if response and 'id' in response:
            self.test_blog_id = response['id']
            print(f"   Blog ID: {self.test_blog_id}")
            return True
        return False

    def test_get_blogs(self):
        """Test getting all blogs (feed)"""
        response = self.run_test(
            "Get Blogs Feed",
            "GET",
            "blogs",
            200
        )
        
        if response and isinstance(response, list):
            print(f"   Found {len(response)} blogs")
            return True
        return False

    def test_get_single_blog(self):
        """Test getting a single blog by ID"""
        if not self.test_blog_id:
            self.log_test("Get Single Blog", False, "No test blog ID available")
            return False
        
        response = self.run_test(
            "Get Single Blog",
            "GET",
            f"blogs/{self.test_blog_id}",
            200
        )
        
        if response and 'id' in response and response['id'] == self.test_blog_id:
            print(f"   Blog title: {response.get('title', 'N/A')}")
            return True
        return False

    def test_search_blogs(self):
        """Test blog search functionality"""
        response = self.run_test(
            "Search Blogs",
            "GET",
            "blogs/search?keyword=test",
            200
        )
        
        if response and isinstance(response, list):
            print(f"   Found {len(response)} blogs matching 'test'")
            return True
        return False

    def test_add_comment(self):
        """Test adding a comment to a blog"""
        if not self.test_blog_id:
            self.log_test("Add Comment", False, "No test blog ID available")
            return False
        
        data = {
            "content": "This is a test comment on the blog post!"
        }
        
        response = self.run_test(
            "Add Comment",
            "POST",
            f"blogs/{self.test_blog_id}/comments",
            200,
            data=data
        )
        
        if response and 'id' in response:
            self.test_comment_id = response['id']
            print(f"   Comment ID: {self.test_comment_id}")
            return True
        return False

    def test_get_comments(self):
        """Test getting comments for a blog"""
        if not self.test_blog_id:
            self.log_test("Get Comments", False, "No test blog ID available")
            return False
        
        response = self.run_test(
            "Get Comments",
            "GET",
            f"blogs/{self.test_blog_id}/comments",
            200
        )
        
        if response and isinstance(response, list):
            print(f"   Found {len(response)} comments")
            return True
        return False

    def test_toggle_favorite(self):
        """Test favoriting/unfavoriting a blog"""
        if not self.test_blog_id:
            self.log_test("Toggle Favorite", False, "No test blog ID available")
            return False
        
        # First favorite
        response = self.run_test(
            "Add to Favorites",
            "POST",
            f"blogs/{self.test_blog_id}/favorite",
            200
        )
        
        if response and 'favorited' in response:
            print(f"   Favorited: {response['favorited']}")
            
            # Then unfavorite
            response2 = self.run_test(
                "Remove from Favorites",
                "POST",
                f"blogs/{self.test_blog_id}/favorite",
                200
            )
            
            if response2 and 'favorited' in response2:
                print(f"   Favorited: {response2['favorited']}")
                return True
        
        return False

    def test_get_user_blogs(self):
        """Test getting blogs by specific user"""
        if not self.user_id:
            self.log_test("Get User Blogs", False, "No user ID available")
            return False
        
        response = self.run_test(
            "Get User Blogs",
            "GET",
            f"users/{self.user_id}/blogs",
            200
        )
        
        if response and isinstance(response, list):
            print(f"   Found {len(response)} blogs by user")
            return True
        return False

    def test_get_user_profile(self):
        """Test getting another user's profile"""
        if not self.user_id:
            self.log_test("Get User Profile", False, "No user ID available")
            return False
        
        response = self.run_test(
            "Get User Profile",
            "GET",
            f"users/{self.user_id}",
            200
        )
        
        if response and 'id' in response:
            print(f"   Username: {response.get('username', 'N/A')}")
            return True
        return False

    def run_all_tests(self):
        """Run all tests in sequence"""
        print("🚀 Starting Blog Platform API Tests")
        print(f"   Base URL: {self.base_url}")
        print("=" * 60)
        
        # Authentication tests
        if not self.test_user_registration():
            print("❌ Registration failed, stopping tests")
            return False
        
        self.test_user_login()
        
        # User profile tests
        self.test_get_current_user()
        self.test_update_user_profile()
        self.test_get_user_profile()
        
        # Blog tests
        self.test_create_blog()
        self.test_get_blogs()
        self.test_get_single_blog()
        self.test_search_blogs()
        self.test_get_user_blogs()
        
        # Comment tests
        self.test_add_comment()
        self.test_get_comments()
        
        # Favorite tests
        self.test_toggle_favorite()
        
        # Print summary
        print("\n" + "=" * 60)
        print(f"📊 Test Summary: {self.tests_passed}/{self.tests_run} tests passed")
        
        if self.tests_passed == self.tests_run:
            print("🎉 All tests passed!")
            return True
        else:
            print(f"⚠️  {self.tests_run - self.tests_passed} tests failed")
            return False

def main():
    tester = BlogPlatformTester()
    success = tester.run_all_tests()
    
    # Save detailed results
    results = {
        "timestamp": datetime.now().isoformat(),
        "total_tests": tester.tests_run,
        "passed_tests": tester.tests_passed,
        "success_rate": f"{(tester.tests_passed/tester.tests_run)*100:.1f}%" if tester.tests_run > 0 else "0%",
        "test_details": tester.test_results
    }
    
    with open('/app/backend_test_results.json', 'w') as f:
        json.dump(results, f, indent=2)
    
    print(f"\n📄 Detailed results saved to: /app/backend_test_results.json")
    
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())