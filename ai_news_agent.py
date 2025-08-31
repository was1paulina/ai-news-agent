import asyncio
import aiohttp
import json
import smtplib
import requests
import feedparser
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from dataclasses import dataclass
from typing import List, Dict, Any
import os
from urllib.parse import quote

@dataclass
class NewsItem:
    title: str
    description: str
    url: str
    source: str
    published_date: datetime
    significance: str = ""

class AINewsDigestAgent:
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.claude_api_key = config.get('anthropic_api_key')
        self.news_sources = [
            'https://feeds.feedburner.com/oreilly/radar',
            'https://rss.cnn.com/rss/edition.rss',
            'https://feeds.a16z.com/a16z.rss',
            'https://blog.openai.com/rss.xml',
            'https://www.anthropic.com/news/rss.xml'
        ]
        self.github_repos = [
            'openai/openai-python',
            'anthropics/anthropic-sdk-python',
            'microsoft/DeepSpeed',
            'huggingface/transformers',
            'pytorch/pytorch'
        ]
        
    async def fetch_rss_news(self) -> List[NewsItem]:
        """Fetch news from RSS feeds"""
        news_items = []
        yesterday = datetime.now() - timedelta(days=1)
        
        for feed_url in self.news_sources:
            try:
                feed = feedparser.parse(feed_url)
                for entry in feed.entries:
                    published = datetime(*entry.published_parsed[:6]) if hasattr(entry, 'published_parsed') and entry.published_parsed else datetime.now()
                    
                    if published >= yesterday:
                        # Filter for AI-related content
                        if self._is_ai_related(entry.title + " " + entry.get('summary', '')):
                            news_items.append(NewsItem(
                                title=entry.title,
                                description=entry.get('summary', '')[:200] + "...",
                                url=entry.link,
                                source=feed.feed.title if hasattr(feed, 'feed') else 'Unknown',
                                published_date=published
                            ))
            except Exception as e:
                print(f"Error fetching RSS from {feed_url}: {e}")
                
        return news_items
    
    async def fetch_github_activity(self) -> List[NewsItem]:
        """Fetch recent GitHub activity from AI repositories"""
        news_items = []
        yesterday = (datetime.now() - timedelta(days=1)).isoformat()
        
        headers = {'Authorization': f'token {self.config.get("github_token", "")}'}
        
        for repo in self.github_repos:
            try:
                # Fetch recent releases
                url = f'https://api.github.com/repos/{repo}/releases'
                async with aiohttp.ClientSession() as session:
                    async with session.get(url, headers=headers) as response:
                        if response.status == 200:
                            releases = await response.json()
                            for release in releases[:3]:  # Latest 3 releases
                                published = datetime.fromisoformat(release['published_at'].replace('Z', '+00:00'))
                                if published >= datetime.now() - timedelta(days=1):
                                    news_items.append(NewsItem(
                                        title=f"New Release: {repo} {release['tag_name']}",
                                        description=release.get('body', '')[:200] + "...",
                                        url=release['html_url'],
                                        source='GitHub',
                                        published_date=published
                                    ))
                                    
                # Fetch recent significant commits
                url = f'https://api.github.com/repos/{repo}/commits'
                async with aiohttp.ClientSession() as session:
                    async with session.get(url, headers=headers) as response:
                        if response.status == 200:
                            commits = await response.json()
                            for commit in commits[:5]:  # Latest 5 commits
                                commit_date = datetime.fromisoformat(commit['commit']['author']['date'].replace('Z', '+00:00'))
                                if commit_date >= datetime.now() - timedelta(days=1):
                                    message = commit['commit']['message']
                                    if len(message) > 50 and ('fix' in message.lower() or 'feature' in message.lower() or 'add' in message.lower()):
                                        news_items.append(NewsItem(
                                            title=f"Significant Update: {repo}",
                                            description=message[:200] + "...",
                                            url=commit['html_url'],
                                            source='GitHub',
                                            published_date=commit_date
                                        ))
                                        
            except Exception as e:
                print(f"Error fetching GitHub data for {repo}: {e}")
                
        return news_items
    
    async def fetch_social_media_mentions(self) -> List[NewsItem]:
        """Fetch AI-related social media posts (placeholder - requires API keys)"""
        # This would require Twitter API, Reddit API, etc.
        # For now, returning empty list
        # You can implement Twitter API v2, Reddit API, etc. here
        return []
    
    def _is_ai_related(self, text: str) -> bool:
        """Check if content is AI-related"""
        ai_keywords = ['artificial intelligence', 'machine learning', 'deep learning', 'neural network', 
                      'llm', 'gpt', 'claude', 'openai', 'anthropic', 'transformer', 'ai model',
                      'generative ai', 'chatbot', 'nlp', 'computer vision', 'reinforcement learning']
        text_lower = text.lower()
        return any(keyword in text_lower for keyword in ai_keywords)
    
    async def generate_digest_with_claude(self, news_items: List[NewsItem]) -> str:
        """Use Claude to generate a digest of the news items"""
        if not news_items:
            return "No significant AI news found in the last 24 hours."
            
        # Prepare news data for Claude
        news_data = []
        for item in news_items:
            news_data.append({
                'title': item.title,
                'description': item.description,
                'url': item.url,
                'source': item.source
            })
        
        prompt = f"""
        Please create a well-structured AI news digest from the following news items from the last 24 hours. 
        For each item, provide:
        1. A compelling title
        2. A concise 2-3 sentence summary
        3. Why this is significant for the AI community
        
        Format the response as a clean, readable digest with clear sections.
        
        News items:
        {json.dumps(news_data, indent=2)}
        
        Create an engaging digest that highlights the most important developments.
        """
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    'https://api.anthropic.com/v1/messages',
                    headers={
                        'Content-Type': 'application/json',
                        'x-api-key': self.claude_api_key,
                        'anthropic-version': '2023-06-01'
                    },
                    json={
                        'model': 'claude-3-sonnet-20240229',
                        'max_tokens': 2000,
                        'messages': [{'role': 'user', 'content': prompt}]
                    }
                ) as response:
                    result = await response.json()
                    return result['content'][0]['text']
        except Exception as e:
            print(f"Error generating digest with Claude: {e}")
            return self._generate_simple_digest(news_items)
    
    def _generate_simple_digest(self, news_items: List[NewsItem]) -> str:
        """Fallback digest generation without Claude"""
        digest = f"# AI News Digest - {datetime.now().strftime('%Y-%m-%d')}\n\n"
        
        for i, item in enumerate(news_items[:10], 1):  # Top 10 items
            digest += f"## {i}. {item.title}\n"
            digest += f"{item.description}\n"
            digest += f"**Source:** {item.source}\n"
            digest += f"**Link:** {item.url}\n\n"
            
        return digest
    
    def send_email(self, digest: str):
        """Send digest via email"""
        try:
            msg = MIMEMultipart()
            msg['From'] = self.config['email']['from_address']
            msg['To'] = self.config['email']['to_address']
            msg['Subject'] = f"AI News Digest - {datetime.now().strftime('%Y-%m-%d')}"
            
            msg.attach(MIMEText(digest, 'plain'))
            
            server = smtplib.SMTP(self.config['email']['smtp_server'], self.config['email']['smtp_port'])
            server.starttls()
            server.login(self.config['email']['username'], self.config['email']['password'])
            text = msg.as_string()
            server.sendmail(self.config['email']['from_address'], self.config['email']['to_address'], text)
            server.quit()
            print("Email sent successfully!")
        except Exception as e:
            print(f"Error sending email: {e}")
    
    def post_to_telegram(self, digest: str):
        """Post digest to Telegram channel"""
        try:
            bot_token = self.config['telegram']['bot_token']
            chat_id = self.config['telegram']['chat_id']
            
            # Telegram has a 4096 character limit
            if len(digest) > 4000:
                digest = digest[:4000] + "...\n\n[Digest truncated due to length]"
            
            url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
            data = {
                'chat_id': chat_id,
                'text': digest,
                'parse_mode': 'Markdown'
            }
            
            response = requests.post(url, data=data)
            if response.status_code == 200:
                print("Posted to Telegram successfully!")
            else:
                print(f"Error posting to Telegram: {response.text}")
        except Exception as e:
            print(f"Error posting to Telegram: {e}")
    
    def post_to_notion(self, digest: str, news_items: List[NewsItem]):
        """Post digest to Notion database"""
        try:
            notion_token = self.config['notion']['token']
            database_id = self.config['notion']['database_id']
            
            headers = {
                'Authorization': f'Bearer {notion_token}',
                'Content-Type': 'application/json',
                'Notion-Version': '2022-06-28'
            }
            
            # Create a new page in the database
            data = {
                'parent': {'database_id': database_id},
                'properties': {
                    'Title': {
                        'title': [
                            {
                                'text': {
                                    'content': f"AI News Digest - {datetime.now().strftime('%Y-%m-%d')}"
                                }
                            }
                        ]
                    },
                    'Date': {
                        'date': {
                            'start': datetime.now().isoformat()
                        }
                    },
                    'Items Count': {
                        'number': len(news_items)
                    }
                },
                'children': [
                    {
                        'object': 'block',
                        'type': 'paragraph',
                        'paragraph': {
                            'rich_text': [
                                {
                                    'type': 'text',
                                    'text': {
                                        'content': digest
                                    }
                                }
                            ]
                        }
                    }
                ]
            }
            
            response = requests.post(
                'https://api.notion.com/v1/pages',
                headers=headers,
                json=data
            )
            
            if response.status_code == 200:
                print("Posted to Notion successfully!")
            else:
                print(f"Error posting to Notion: {response.text}")
        except Exception as e:
            print(f"Error posting to Notion: {e}")
    
    def post_to_linkedin(self, digest: str):
        """Post digest to LinkedIn (simplified version)"""
        try:
            # LinkedIn API requires OAuth2 authentication
            # This is a simplified version - you'll need to implement full OAuth2 flow
            access_token = self.config['linkedin']['access_token']
            person_id = self.config['linkedin']['person_id']
            
            # Shorten digest for LinkedIn (max ~3000 chars recommended)
            short_digest = digest[:2000] + "...\n\n#AI #MachineLearning #TechNews" if len(digest) > 2000 else digest + "\n\n#AI #MachineLearning #TechNews"
            
            url = 'https://api.linkedin.com/v2/ugcPosts'
            headers = {
                'Authorization': f'Bearer {access_token}',
                'Content-Type': 'application/json'
            }
            
            data = {
                'author': f'urn:li:person:{person_id}',
                'lifecycleState': 'PUBLISHED',
                'specificContent': {
                    'com.linkedin.ugc.ShareContent': {
                        'shareCommentary': {
                            'text': short_digest
                        },
                        'shareMediaCategory': 'NONE'
                    }
                },
                'visibility': {
                    'com.linkedin.ugc.MemberNetworkVisibility': 'PUBLIC'
                }
            }
            
            response = requests.post(url, headers=headers, json=data)
            if response.status_code == 201:
                print("Posted to LinkedIn successfully!")
            else:
                print(f"Error posting to LinkedIn: {response.text}")
        except Exception as e:
            print(f"Error posting to LinkedIn: {e}")
    
    async def run_daily_digest(self):
        """Main function to run the daily digest"""
        print(f"Starting AI News Digest - {datetime.now()}")
        
        # Collect news from all sources
        news_items = []
        
        # Fetch RSS news
        rss_news = await self.fetch_rss_news()
        news_items.extend(rss_news)
        
        # Fetch GitHub activity
        github_news = await self.fetch_github_activity()
        news_items.extend(github_news)
        
        # Fetch social media (placeholder)
        social_news = await self.fetch_social_media_mentions()
        news_items.extend(social_news)
        
        # Remove duplicates and sort by date
        unique_news = list({item.url: item for item in news_items}.values())
        unique_news.sort(key=lambda x: x.published_date, reverse=True)
        
        if not unique_news:
            print("No news items found.")
            return
        
        print(f"Found {len(unique_news)} news items")
        
        # Generate digest with Claude
        digest = await self.generate_digest_with_claude(unique_news)
        
        # Distribute to all platforms
        if self.config.get('email', {}).get('enabled', False):
            self.send_email(digest)
        
        if self.config.get('telegram', {}).get('enabled', False):
            self.post_to_telegram(digest)
        
        if self.config.get('notion', {}).get('enabled', False):
            self.post_to_notion(digest, unique_news)
        
        if self.config.get('linkedin', {}).get('enabled', False):
            self.post_to_linkedin(digest)
        
        print("Daily digest completed!")

# Configuration example
def load_config():
    return {
        'anthropic_api_key': os.getenv('ANTHROPIC_API_KEY'),
        'github_token': os.getenv('GITHUB_TOKEN'),
        'email': {
            'enabled': True,
            'smtp_server': 'smtp.gmail.com',
            'smtp_port': 587,
            'from_address': os.getenv('EMAIL_FROM'),
            'to_address': os.getenv('EMAIL_TO'),
            'username': os.getenv('EMAIL_USERNAME'),
            'password': os.getenv('EMAIL_PASSWORD')
        },
        'telegram': {
            'enabled': True,
            'bot_token': os.getenv('TELEGRAM_BOT_TOKEN'),
            'chat_id': os.getenv('TELEGRAM_CHAT_ID')
        },
        'notion': {
            'enabled': True,
            'token': os.getenv('NOTION_TOKEN'),
            'database_id': os.getenv('NOTION_DATABASE_ID')
        },
        'linkedin': {
            'enabled': False,  # Requires complex OAuth2 setup
            'access_token': os.getenv('LINKEDIN_ACCESS_TOKEN'),
            'person_id': os.getenv('LINKEDIN_PERSON_ID')
        }
    }

# Main execution
async def main():
    config = load_config()
    agent = AINewsDigestAgent(config)
    await agent.run_daily_digest()

if __name__ == "__main__":
    asyncio.run(main())
