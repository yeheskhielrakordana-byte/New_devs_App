import React, { useEffect, useState } from "react";
import { RevenueSummary } from "./RevenueSummary";
import { SecureAPI } from "../lib/secureApi";

interface TenantProperty {
  id: string;
  name: string;
  timezone: string;
}

const PERIOD_OPTIONS = [
  { value: "2024-03", label: "March 2024", year: 2024, month: 3 },
  { value: "2024-02", label: "February 2024", year: 2024, month: 2 },
  { value: "2024-04", label: "April 2024", year: 2024, month: 4 },
  { value: "all", label: "All Time", year: undefined, month: undefined },
];

const Dashboard: React.FC = () => {
  const [properties, setProperties] = useState<TenantProperty[]>([]);
  const [selectedProperty, setSelectedProperty] = useState<string>("");
  const [selectedPeriod, setSelectedPeriod] = useState<string>("2024-03");
  const [loadingProperties, setLoadingProperties] = useState<boolean>(true);
  const [propertiesError, setPropertiesError] = useState<string>("");

  useEffect(() => {
    let active = true;
    const loadProperties = async () => {
      setLoadingProperties(true);
      setPropertiesError("");
      try {
        const res = await SecureAPI.getDashboardProperties();
        if (!active) return;
        const list = res?.properties || [];
        setProperties(list);
        if (list.length > 0) {
          setSelectedProperty((prev) =>
            list.some((p) => p.id === prev) ? prev : list[0].id
          );
        } else {
          setSelectedProperty("");
        }
      } catch (err) {
        if (!active) return;
        console.error("Failed to load tenant properties:", err);
        setPropertiesError("Failed to load properties for your account.");
      } finally {
        if (active) setLoadingProperties(false);
      }
    };

    loadProperties();
    return () => {
      active = false;
    };
  }, []);

  const periodObj =
    PERIOD_OPTIONS.find((p) => p.value === selectedPeriod) || PERIOD_OPTIONS[0];

  return (
    <div className="p-4 lg:p-6 min-h-full">
      <div className="max-w-7xl mx-auto">
        <h1 className="text-2xl font-bold mb-6 text-gray-900">Property Management Dashboard</h1>

        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-4 lg:p-6">
          <div className="mb-6">
            <div className="flex flex-col sm:flex-row sm:justify-between sm:items-start gap-4">
              <div>
                <h2 className="text-lg lg:text-xl font-medium text-gray-900 mb-2">Revenue Overview</h2>
                <p className="text-sm lg:text-base text-gray-600">
                  Monthly performance insights for your properties
                </p>
              </div>

              <div className="flex flex-col sm:flex-row gap-3">
                {/* Period Selector */}
                <div className="flex flex-col">
                  <label className="text-xs font-medium text-gray-700 mb-1">Period</label>
                  <select
                    value={selectedPeriod}
                    onChange={(e) => setSelectedPeriod(e.target.value)}
                    className="block w-full sm:w-auto min-w-[160px] px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-blue-500 focus:border-blue-500 text-sm"
                  >
                    {PERIOD_OPTIONS.map((period) => (
                      <option key={period.value} value={period.value}>
                        {period.label}
                      </option>
                    ))}
                  </select>
                </div>

                {/* Property Selector */}
                <div className="flex flex-col">
                  <label className="text-xs font-medium text-gray-700 mb-1">Select Property</label>
                  <select
                    value={selectedProperty}
                    onChange={(e) => setSelectedProperty(e.target.value)}
                    disabled={loadingProperties || properties.length === 0}
                    className="block w-full sm:w-auto min-w-[220px] px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-blue-500 focus:border-blue-500 text-sm disabled:bg-gray-100"
                  >
                    {loadingProperties ? (
                      <option value="">Loading properties...</option>
                    ) : properties.length === 0 ? (
                      <option value="">No properties available</option>
                    ) : (
                      properties.map((property) => (
                        <option key={property.id} value={property.id}>
                          {property.name} ({property.timezone})
                        </option>
                      ))
                    )}
                  </select>
                </div>
              </div>
            </div>
          </div>

          <div className="space-y-6">
            {propertiesError ? (
              <div className="p-4 text-red-500 bg-red-50 rounded-lg">{propertiesError}</div>
            ) : selectedProperty ? (
              <RevenueSummary
                propertyId={selectedProperty}
                month={periodObj.month}
                year={periodObj.year}
              />
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
};

export default Dashboard;
