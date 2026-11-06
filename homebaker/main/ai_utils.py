"""
AI & Analytics Utilities for Home Baker System
Includes: Recommendation Engine, Smart Pricing, Business Insights, Predictions
"""

from django.db.models import Q, Count, Sum, Avg, F, DecimalField
from django.db.models.functions import TruncMonth, TruncWeek
from django.utils import timezone
from datetime import timedelta
from decimal import Decimal
import statistics
from .models import Cake, Order, OrderItem, Review, Expense, BakerProfile, Wallet


class RecommendationEngine:
    """AI-based cake recommendation system"""
    
    @staticmethod
    def get_recommendations_for_user(user, limit=5):
        """Get personalized cake recommendations for a user"""
        recommendations = []
        
        # 1. Based on order history
        user_orders = Order.objects.filter(customer=user, status='delivered')
        if user_orders.exists():
            # Get flavors and occasions from user's past orders
            ordered_cakes = Cake.objects.filter(
                order_items__order__in=user_orders
            ).distinct()
            
            # Find similar cakes
            if ordered_cakes.exists():
                flavors = ordered_cakes.values_list('flavor', flat=True).distinct()
                occasions = ordered_cakes.values_list('occasion', flat=True).distinct()
                
                similar_cakes = Cake.objects.filter(
                    Q(flavor__in=flavors) | Q(occasion__in=occasions),
                    is_available=True
                ).exclude(
                    id__in=ordered_cakes.values_list('id', flat=True)
                ).distinct()[:limit]
                
                recommendations.extend(similar_cakes)
        
        # 2. Based on ratings (popular cakes)
        if len(recommendations) < limit:
            popular_cakes = Cake.objects.filter(
                is_available=True,
                average_rating__gte=4.0
            ).order_by('-average_rating', '-order_count')[:limit]
            
            for cake in popular_cakes:
                if cake not in recommendations:
                    recommendations.append(cake)
        
        # 3. Trending cakes (recent orders)
        if len(recommendations) < limit:
            trending_cakes = Cake.objects.filter(
                is_available=True
            ).annotate(
                recent_orders=Count('order_items', filter=Q(
                    order_items__order__created_at__gte=timezone.now() - timedelta(days=7)
                ))
            ).order_by('-recent_orders', '-order_count')[:limit]
            
            for cake in trending_cakes:
                if cake not in recommendations:
                    recommendations.append(cake)
        
        # 4. Fill with available cakes if still needed
        if len(recommendations) < limit:
            available_cakes = Cake.objects.filter(
                is_available=True
            ).exclude(
                id__in=[c.id for c in recommendations]
            ).order_by('-created_at')[:limit - len(recommendations)]
            
            recommendations.extend(available_cakes)
        
        return recommendations[:limit]
    
    @staticmethod
    def get_trending_cakes(limit=5):
        """Get trending cakes based on recent orders"""
        return Cake.objects.filter(
            is_available=True
        ).annotate(
            recent_orders=Count('order_items', filter=Q(
                order_items__order__created_at__gte=timezone.now() - timedelta(days=7)
            ))
        ).order_by('-recent_orders', '-average_rating')[:limit]


class SmartPricing:
    """Smart pricing suggestions based on analytics"""
    
    @staticmethod
    def suggest_price(cake, base_price=None):
        """Suggest optimal price for a cake"""
        if base_price is None:
            base_price = cake.price
        
        # Get similar cakes
        similar_cakes = Cake.objects.filter(
            Q(flavor=cake.flavor) | Q(occasion=cake.occasion),
            is_available=True
        ).exclude(id=cake.id)
        
        if similar_cakes.exists():
            avg_price = similar_cakes.aggregate(Avg('price'))['price__avg']
            if avg_price:
                # Suggest price within 10% of average
                suggested_price = avg_price * Decimal('1.05')  # 5% above average
                return {
                    'suggested_price': round(suggested_price, 2),
                    'market_average': round(avg_price, 2),
                    'current_price': float(base_price),
                    'recommendation': 'increase' if base_price < avg_price else 'decrease'
                }
        
        return {
            'suggested_price': float(base_price),
            'market_average': None,
            'current_price': float(base_price),
            'recommendation': 'maintain'
        }
    
    @staticmethod
    def detect_low_stock_cakes(baker=None, threshold=5):
        """Detect cakes with low stock"""
        queryset = Cake.objects.filter(is_available=True, stock_quantity__lte=threshold)
        if baker:
            queryset = queryset.filter(baker=baker)
        return queryset.order_by('stock_quantity')


class BusinessInsights:
    """Generate business insights and analytics"""
    
    @staticmethod
    def get_revenue_analytics(baker=None, days=30):
        """Get revenue analytics for specified period"""
        start_date = timezone.now() - timedelta(days=days)
        
        queryset = Order.objects.filter(
            created_at__gte=start_date,
            payment_status='paid'
        )
        
        if baker:
            queryset = queryset.filter(items__cake__baker=baker).distinct()
        
        total_revenue = queryset.aggregate(
            total=Sum('total_amount')
        )['total'] or Decimal('0.00')
        
        # Monthly breakdown
        monthly_data = queryset.annotate(
            month=TruncMonth('created_at')
        ).values('month').annotate(
            revenue=Sum('total_amount')
        ).order_by('month')
        
        return {
            'total_revenue': float(total_revenue),
            'period_days': days,
            'monthly_breakdown': [
                {
                    'month': item['month'].strftime('%Y-%m'),
                    'revenue': float(item['revenue'])
                }
                for item in monthly_data
            ]
        }
    
    @staticmethod
    def get_profit_analytics(baker, days=30):
        """Calculate profit after expenses and commission"""
        start_date = timezone.now() - timedelta(days=days)
        
        # Get revenue
        orders = Order.objects.filter(
            items__cake__baker=baker,
            created_at__gte=start_date,
            payment_status='paid'
        ).distinct()
        
        revenue = orders.aggregate(
            total=Sum('total_amount')
        )['total'] or Decimal('0.00')
        
        # Calculate commission
        baker_profile = BakerProfile.objects.get(user_profile__user=baker)
        commission = revenue * (baker_profile.commission_rate / 100)
        
        # Calculate expenses (40% of Revenue - Commission)
        expenses = (revenue - commission) * Decimal('0.40')
        
        # Calculate profit
        profit = revenue - expenses - commission
        
        return {
            'revenue': float(revenue),
            'expenses': float(expenses),
            'commission': float(commission),
            'profit': float(profit),
            'profit_margin': float((profit / revenue * 100) if revenue > 0 else 0),
            'period_days': days
        }
    
    @staticmethod
    def get_growth_prediction(baker=None, days=30):
        """Simple growth prediction based on recent trends"""
        # Get last 30 days and previous 30 days
        recent_start = timezone.now() - timedelta(days=days)
        previous_start = recent_start - timedelta(days=days)
        
        queryset = Order.objects.filter(payment_status='paid')
        if baker:
            queryset = queryset.filter(items__cake__baker=baker).distinct()
        
        recent_revenue = queryset.filter(
            created_at__gte=recent_start
        ).aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
        
        previous_revenue = queryset.filter(
            created_at__gte=previous_start,
            created_at__lt=recent_start
        ).aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
        
        if previous_revenue > 0:
            growth_rate = ((recent_revenue - previous_revenue) / previous_revenue) * 100
            predicted_next = recent_revenue * (1 + growth_rate / 100)
        else:
            growth_rate = 0
            predicted_next = recent_revenue
        
        return {
            'recent_revenue': float(recent_revenue),
            'previous_revenue': float(previous_revenue),
            'growth_rate': float(growth_rate),
            'predicted_next_period': float(predicted_next),
            'trend': 'increasing' if growth_rate > 0 else 'decreasing' if growth_rate < 0 else 'stable'
        }
    
    @staticmethod
    def get_demand_prediction(cake, days=7):
        """Predict demand for a cake based on historical data"""
        # Get historical orders for this cake
        historical_orders = OrderItem.objects.filter(
            cake=cake,
            order__created_at__gte=timezone.now() - timedelta(days=30)
        )
        
        if historical_orders.exists():
            # Calculate average orders per week
            weekly_avg = historical_orders.count() / 4  # Approximate weeks
            predicted_demand = weekly_avg * (days / 7)
            
            return {
                'predicted_orders': round(predicted_demand, 1),
                'confidence': 'high' if historical_orders.count() > 10 else 'medium' if historical_orders.count() > 5 else 'low',
                'historical_orders': historical_orders.count()
            }
        
        return {
            'predicted_orders': 0,
            'confidence': 'low',
            'historical_orders': 0
        }
    
    @staticmethod
    def generate_insights(baker=None):
        """Generate automatic business insights"""
        insights = []
        
        # Revenue insights
        revenue_data = BusinessInsights.get_revenue_analytics(baker, days=30)
        if revenue_data['total_revenue'] > 0:
            insights.append({
                'type': 'revenue',
                'message': f"Total revenue in last 30 days: ₹{revenue_data['total_revenue']:,.2f}",
                'priority': 'info'
            })
        
        # Profit insights
        if baker:
            profit_data = BusinessInsights.get_profit_analytics(baker, days=30)
            if profit_data['profit'] > 0:
                insights.append({
                    'type': 'profit',
                    'message': f"Profit increased by ₹{profit_data['profit']:,.2f} (Margin: {profit_data['profit_margin']:.1f}%)",
                    'priority': 'success'
                })
            else:
                insights.append({
                    'type': 'profit',
                    'message': f"Loss of ₹{abs(profit_data['profit']):,.2f} - Review expenses",
                    'priority': 'warning'
                })
        
        # Growth insights
        growth_data = BusinessInsights.get_growth_prediction(baker, days=30)
        if growth_data['growth_rate'] > 10:
            insights.append({
                'type': 'growth',
                'message': f"Revenue growth: {growth_data['growth_rate']:.1f}% - Excellent performance!",
                'priority': 'success'
            })
        elif growth_data['growth_rate'] < -10:
            insights.append({
                'type': 'growth',
                'message': f"Revenue declined by {abs(growth_data['growth_rate']):.1f}% - Action needed",
                'priority': 'warning'
            })
        
        # Low stock alerts
        low_stock = SmartPricing.detect_low_stock_cakes(baker, threshold=5)
        if low_stock.exists():
            insights.append({
                'type': 'stock',
                'message': f"{low_stock.count()} cake(s) running low on stock",
                'priority': 'warning',
                'data': list(low_stock.values('id', 'name', 'stock_quantity'))
            })
        
        # Trending cakes
        trending = RecommendationEngine.get_trending_cakes(limit=3)
        if trending.exists():
            insights.append({
                'type': 'trending',
                'message': f"{trending.count()} trending cake(s) detected",
                'priority': 'info',
                'data': list(trending.values('id', 'name', 'order_count'))
            })
        
        return insights


class CakeDesigner:
    """AI Cake Designer using Gemini"""
    
    @staticmethod
    def generate_custom_design(requirements):
        """Generate cake design based on requirements"""
        import google.generativeai as genai
        from django.conf import settings
        
        # Configure API
        try:
            genai.configure(api_key=settings.GEMINI_API_KEY)
            model = genai.GenerativeModel('models/gemini-2.5-flash')
        except Exception as e:
            print(f"Gemini Config Error: {e}")
            return {
                'error': f"AI Service Unavailable: {str(e)}",
                'image_url': 'https://images.unsplash.com/photo-1557308536-ee471ef2c39a?w=800'
            }
            
        # Construct Prompt
        prompt = f"""
        You are a professional cake designer AI.
        
        Your task is to generate a realistic and attractive custom cake design image description and detailed design guide.
        
        User Requirements:
        Size: {requirements.get('size')}
        Shape: {requirements.get('shape')}
        Flavor: {requirements.get('flavor')}
        Primary Colors: {requirements.get('primary_colors')}
        Occasion: {requirements.get('occasion')}
        Design Style: {requirements.get('design_style')}
        Message on Cake: {requirements.get('message_on_cake')}
        Extra Instructions: {requirements.get('extra_instructions')}
        
        Instructions:
        1.  Generate a highly realistic cake design description.
        2.  The cake must look professionally baked and decorated.
        3.  Use premium bakery styling.
        4.  Ensure the cake matches all user requirements.

        Output Format (JSON):
        {{
            "image_description": "Detailed visual description of the cake...",
            "design_instructions": "Step-by-step decoration guide for the baker...",
            "estimated_price": "Estimated price in INR (number only, e.g. 1500)",
            "summary": "Short catchy summary of the design..."
        }}
        
        Return ONLY valid JSON.
        """
        
        try:
            response = model.generate_content(prompt)
            import json
            import re
            
            # Clean response
            text = response.text
            # Extract JSON if wrapped in markdown code blocks
            match = re.search(r'```json\n(.*?)\n```', text, re.DOTALL)
            if match:
                text = match.group(1)
            
            data = json.loads(text)
            
            # Generate Image URL using Pollinations.ai (Generative AI)
            import urllib.parse
            import random
            
            # Use the detailed image description from Gemini, or fall back to requirements if missing
            image_prompt = data.get('image_description', f"{requirements.get('design_style')} {requirements.get('flavor')} Cake {requirements.get('occasion')} {requirements.get('primary_colors')}")
            
            # Truncate prompt to avoid URL length issues (safe limit)
            if len(image_prompt) > 800:
                image_prompt = image_prompt[:800]
            
            # Add some enhancements to the prompt for better quality
            enhanced_prompt = f"{image_prompt}, detailed, realistic, 8k, professional food photography, cinematic lighting, appetizing"
            
            encoded_prompt = urllib.parse.quote(enhanced_prompt)
            # Random seed to ensure uniqueness
            seed = random.randint(1, 1000000)
            
            # Generate Images
            image_urls = []
            fallback_image_urls = []
            
            # Check for Leonardo API Key
            if settings.LEONARDO_API_KEY:
                try:
                    import time
                    import requests
                    
                    print("DEBUG: Attempting to use Leonardo.ai...")
                    
                    # 1. Create Generation Job
                    url = "https://cloud.leonardo.ai/api/rest/v1/generations"
                    
                    image_prompt = data.get('image_description', f"{requirements.get('design_style')} {requirements.get('flavor')} Cake {requirements.get('occasion')}")
                    enhanced_prompt = f"{image_prompt}, detailed, realistic, 8k, professional food photography, cinematic lighting, appetizing, high resolution"
                    
                    payload = {
                        "prompt": enhanced_prompt,
                        "modelId": "6b645e3a-d64f-4341-a6d8-7a3690fbf042", # Leonardo Phoenix Model (High Quality)
                        "width": 1024,
                        "height": 768,
                        "num_images": 4,
                        "alchemy": True,
                        "presetStyle": "PHOTOGRAPHY"
                    }
                    
                    headers = {
                        "accept": "application/json",
                        "content-type": "application/json",
                        "authorization": f"Bearer {settings.LEONARDO_API_KEY}"
                    }
                    
                    response = requests.post(url, json=payload, headers=headers)
                    
                    if response.status_code == 200:
                        generation_id = response.json()['sdGenerationJob']['generationId']
                        print(f"DEBUG: Leonardo Job ID: {generation_id}")
                        
                        # 2. Poll for Completion
                        wait_time = 0
                        max_wait = 60 # 60 seconds max timeout
                        
                        while wait_time < max_wait:
                            time.sleep(4)
                            wait_time += 4
                            
                            status_url = f"https://cloud.leonardo.ai/api/rest/v1/generations/{generation_id}"
                            status_response = requests.get(status_url, headers=headers)
                            
                            if status_response.status_code == 200:
                                generation_data = status_response.json()
                                status = generation_data['generations_by_pk']['status']
                                
                                if status == 'COMPLETE':
                                    # Extract images
                                    generated_images = generation_data['generations_by_pk']['generated_images']
                                    for img in generated_images:
                                        image_urls.append(img['url'])
                                    print(f"DEBUG: Successfully generated {len(image_urls)} images via Leonardo.")
                                    break
                                elif status == 'FAILED':
                                    print("DEBUG: Leonardo generation FAILED.")
                                    break
                        
                        if not image_urls:
                            print("DEBUG: Leonardo generation timed out or returned no images.")
                            
                    else:
                        print(f"DEBUG: Leonardo API Error: {response.status_code} - {response.text}")
                        
                except Exception as leo_error:
                    print(f"DEBUG: Leonardo Exception: {leo_error}")
            
            # Failover to Pollinations if Leonardo didn't work or wasn't configured
            if not image_urls:
                print("DEBUG: Falling back to Pollinations.ai (Flux)...")
                
                # Construct a Simplified, Keyword-Heavy Prompt for the URL
                flavor = requirements.get('flavor', 'Cake')
                occasion = requirements.get('occasion', 'Celebration')
                style = requirements.get('design_style', 'Elegant')
                colors = requirements.get('primary_colors', 'Colorful')
                shape = requirements.get('shape', 'Round')
                
                # Base keywords
                core_keywords = f"{style} {flavor} Cake, {occasion}, {colors} color theme, {shape} shape"
                
                variations = [
                    "cinematic lighting, professional food photography, 4k resolution",
                    "top down layout, flat lay, high detail, masterpiece",
                    "close up macro shot, delicious creamy texture, bokeh background",
                    "isometric view, 3d render style, vibrant colors, soft studio lighting"
                ]
                
                keywords = f"{flavor},cake"
                
                for i in range(4):
                    variation = variations[i]
                    final_prompt = f"{core_keywords}, {variation}"
                    encoded_prompt = urllib.parse.quote(final_prompt)
                    seed = random.randint(1, 1000000)
                    
                    # Flux model
                    url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1024&height=768&seed={seed}&nologo=true&model=flux"
                    image_urls.append(url)

            # Generate Fallbacks (LoremFlickr) - Always generate these just in case main images are broken
            keywords = f"{requirements.get('flavor')},cake"
            for i in range(4):
                fallback_seed = random.randint(1, 10000)
                fallback_url = f"https://loremflickr.com/800/600/{keywords}?lock={fallback_seed}"
                fallback_image_urls.append(fallback_url)
            
            data['image_url'] = image_urls[0] # Primary
            data['image_urls'] = image_urls   # Variants
            data['fallback_image_urls'] = fallback_image_urls # Unique fallbacks
            
            # Legacy fallback field for backward compatibility
            data['fallback_image_url'] = fallback_image_urls[0]
            
            return data
            
        except Exception as e:
            print(f"AI Generation Error: {e}")
            
            # Simulation Fallback URLs
            import urllib.parse
            import random
            
            # Primary: Pollinations
            image_prompt = f"A high quality realistic photo of a {requirements.get('size')} {requirements.get('shape')} cake, {requirements.get('primary_colors')} color theme, {requirements.get('design_style')} style, for {requirements.get('occasion')}, professional food photography, 8k"
            
            if len(image_prompt) > 800:
                image_prompt = image_prompt[:800]
                
            encoded_prompt = urllib.parse.quote(image_prompt)
            
            image_urls = []
            fallback_image_urls = []
            keywords = f"{requirements.get('flavor')},cake"
            
            variations = [
                "cinematic lighting",
                "top view",
                "macro detail",
                "soft focus"
            ]
            
            for i in range(4):
                variation = variations[i]
                seed = random.randint(1, 1000000)
                url = f"https://image.pollinations.ai/prompt/{encoded_prompt}, {variation}?width=800&height=600&seed={seed}&nologo=true"
                image_urls.append(url)
                
                fallback_seed = random.randint(1, 10000)
                fallback_url = f"https://loremflickr.com/800/600/{keywords}?lock={fallback_seed}"
                fallback_image_urls.append(fallback_url)
            
            return {
                'image_description': f"A beautiful {requirements.get('size')} {requirements.get('shape')} cake in {requirements.get('primary_colors')}. It features a {requirements.get('design_style')} design suitable for a {requirements.get('occasion')}. The frosting is smooth and elegant.",
                'design_instructions': "1. Bake the cake layers as specified.\n2. Apply a crumb coat and chill.\n3. Frost with the primary color buttercream.\n4. Add decorations according to the style.\n5. Pipe the message neatly on top.",
                'estimated_price': "1500",
                'summary': f"Custom {requirements.get('flavor')} cake for {requirements.get('occasion')}",
                'image_url': image_urls[0],
                'image_urls': image_urls,
                'fallback_image_url': fallback_image_urls[0],
                'fallback_image_urls': fallback_image_urls
            }
