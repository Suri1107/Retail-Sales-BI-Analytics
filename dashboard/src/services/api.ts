import axios from 'axios';
import {
  TokenResponse,
  User,
  SalesOverview,
  DailySalesResponse,
  MonthlySalesResponse,
  ProductPerformanceResponse,
  CustomerRFMResponse,
  CountryPerformanceResponse,
  CancellationChurnResponse,
  DataQualityResponse,
  DatasetUploadResponse,
  DatasetProcessResponse,
  DatasetActivateResponse,
  ManifestListResponse,
  ActiveVersionResponse,
  ProductAffinityResponse,
  DataQualityExceptionResponse,
  CustomerSegmentationResponse,
  SalesForecastResponse,
  PurchasePredictionResponse,
  ProductRecommendationResponse,
} from '../types';

const API_BASE_URL = '/api/v1';

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120000, // 120 seconds default to allow unoptimized baseline Gold views
  headers: {
    'Content-Type': 'application/json',
  },
});

// Attach JWT access token to requests
apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('retail_bi_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  const tenantId = localStorage.getItem('retail_bi_tenant');
  if (tenantId) {
    config.headers['X-Tenant-ID'] = tenantId;
  }
  return config;
});

// Response interceptor for unauthorized responses
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response && error.response.status === 401) {
      localStorage.removeItem('retail_bi_token');
      localStorage.removeItem('retail_bi_user');
      window.dispatchEvent(new Event('auth:unauthorized'));
    }
    return Promise.reject(error);
  }
);

export const apiService = {
  // Auth
  async login(credentials: FormData | URLSearchParams | { username: string; password: string }): Promise<TokenResponse> {
    let payload: URLSearchParams;
    if (credentials instanceof URLSearchParams) {
      payload = credentials;
    } else if (credentials instanceof FormData) {
      payload = new URLSearchParams();
      credentials.forEach((value, key) => payload.append(key, value.toString()));
    } else {
      payload = new URLSearchParams();
      payload.append('username', credentials.username);
      payload.append('password', credentials.password);
    }

    const response = await apiClient.post<TokenResponse>('/auth/login', payload.toString(), {
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
      },
    });
    return response.data;
  },

  async getCurrentUser(): Promise<User> {
    const response = await apiClient.get<User>('/auth/me');
    return response.data;
  },

  // Analytics Endpoints
  async getOverview(): Promise<SalesOverview> {
    const response = await apiClient.get<SalesOverview>('/analytics/overview');
    return response.data;
  },

  async getDailyTrends(startDate?: string, endDate?: string, limit: number = 60): Promise<DailySalesResponse> {
    const params: Record<string, any> = { limit };
    if (startDate) params.start_date = startDate;
    if (endDate) params.end_date = endDate;
    const response = await apiClient.get<DailySalesResponse>('/analytics/daily', { params });
    return response.data;
  },

  async getMonthlyTrends(limit: number = 36): Promise<MonthlySalesResponse> {
    const response = await apiClient.get<MonthlySalesResponse>('/analytics/monthly', {
      params: { limit },
    });
    return response.data;
  },

  async getProducts(
    limit: number = 50,
    sortBy: 'net_revenue' | 'total_quantity_sold' | 'average_selling_price' = 'net_revenue'
  ): Promise<ProductPerformanceResponse> {
    const response = await apiClient.get<ProductPerformanceResponse>('/analytics/products', {
      params: { limit, sort_by: sortBy },
    });
    return response.data;
  },

  async getCustomers(limit: number = 100, repeatOnly: boolean = false): Promise<CustomerRFMResponse> {
    const response = await apiClient.get<CustomerRFMResponse>('/analytics/customers', {
      params: { limit, repeat_only: repeatOnly },
    });
    return response.data;
  },

  async getCountries(limit: number = 50): Promise<CountryPerformanceResponse> {
    const response = await apiClient.get<CountryPerformanceResponse>('/analytics/countries', {
      params: { limit },
    });
    return response.data;
  },

  async getCancellations(limit: number = 50): Promise<CancellationChurnResponse> {
    const response = await apiClient.get<CancellationChurnResponse>('/analytics/cancellations', {
      params: { limit },
    });
    return response.data;
  },

  async getDataQuality(datasetId?: string): Promise<DataQualityResponse> {
    const params: Record<string, any> = {};
    if (datasetId) params.dataset_id = datasetId;
    const response = await apiClient.get<DataQualityResponse>('/analytics/data-quality', {
      params,
    });
    return response.data;
  },

  // Dataset Lifecycle Endpoints (Phase 1)
  async getActiveDataset(datasetId: string = 'ONLINE_RETAIL'): Promise<ActiveVersionResponse> {
    const response = await apiClient.get<ActiveVersionResponse>('/datasets/active', {
      params: { dataset_id: datasetId },
    });
    return response.data;
  },

  async getManifests(datasetId: string = 'ONLINE_RETAIL'): Promise<ManifestListResponse> {
    const response = await apiClient.get<ManifestListResponse>('/datasets/manifests', {
      params: { dataset_id: datasetId },
    });
    return response.data;
  },

  async uploadDataset(
    file: File,
    datasetId: string = 'ONLINE_RETAIL',
    onProgress?: (percentCompleted: number) => void
  ): Promise<DatasetUploadResponse> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('dataset_id', datasetId);

    const response = await apiClient.post<DatasetUploadResponse>('/datasets/upload', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      onUploadProgress: (progressEvent) => {
        if (progressEvent.total && onProgress) {
          const percent = Math.round((progressEvent.loaded * 100) / progressEvent.total);
          onProgress(percent);
        }
      },
    });
    return response.data;
  },

  async processDataset(
    uploadId: string,
    fencingToken: number,
    datasetId: string = 'ONLINE_RETAIL'
  ): Promise<DatasetProcessResponse> {
    const response = await apiClient.post<DatasetProcessResponse>('/datasets/process', {
      upload_id: uploadId,
      fencing_token: fencingToken,
      dataset_id: datasetId,
    });
    return response.data;
  },

  async activateDataset(
    uploadId: string,
    fencingToken: number,
    datasetId: string = 'ONLINE_RETAIL'
  ): Promise<DatasetActivateResponse> {
    const response = await apiClient.post<DatasetActivateResponse>('/datasets/activate', {
      upload_id: uploadId,
      fencing_token: fencingToken,
      dataset_id: datasetId,
    });
    return response.data;
  },

  // Analytics Endpoints: Affinity & Quarantined Exceptions (Phase 3)
  async getAffinity(limit: number = 20): Promise<ProductAffinityResponse> {
    const response = await apiClient.get<ProductAffinityResponse>('/analytics/affinity', {
      params: { limit },
      timeout: 90000, // baseline unoptimized view may require longer evaluation
    });
    return response.data;
  },

  async getExceptions(limit: number = 50): Promise<DataQualityExceptionResponse> {
    const response = await apiClient.get<DataQualityExceptionResponse>('/analytics/exceptions', {
      params: { limit },
    });
    return response.data;
  },

  // Machine Learning Readiness Endpoints (Phase 2)
  async getSegmentation(limit: number = 50): Promise<CustomerSegmentationResponse> {
    const response = await apiClient.get<CustomerSegmentationResponse>('/ml/segmentation', {
      params: { limit },
    });
    return response.data;
  },

  async getForecast(horizonDays: number = 30): Promise<SalesForecastResponse> {
    const response = await apiClient.get<SalesForecastResponse>('/ml/forecast', {
      params: { horizon_days: horizonDays },
    });
    return response.data;
  },

  async getPurchasePrediction(customerId: number): Promise<PurchasePredictionResponse> {
    const response = await apiClient.post<PurchasePredictionResponse>('/ml/purchase-prediction', {
      customer_id: customerId,
    });
    return response.data;
  },

  async getRecommendations(
    stockCode?: string,
    customerId?: number,
    topN: number = 5
  ): Promise<ProductRecommendationResponse> {
    const params: Record<string, any> = { top_n: topN };
    if (stockCode) params.stock_code = stockCode;
    if (customerId) params.customer_id = customerId;

    const response = await apiClient.get<ProductRecommendationResponse>('/ml/recommendations', {
      params,
    });
    return response.data;
  },
};

export default apiClient;
